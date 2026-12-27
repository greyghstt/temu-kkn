"""Linux ARM64/x86_64 Landlock + seccomp wrapper for untrusted PDF/OCR commands."""
import ctypes as c
import errno
import os
import resource
import sys

def guard(tool):
    if os.uname().machine not in ('aarch64','x86_64') or tool not in ('pdfinfo','pdftotext','pdftoppm','pdftocairo','mutool','tesseract'):
        raise RuntimeError('unsupported parser')
    for kind,value in [(resource.RLIMIT_AS,512*1024**2),(resource.RLIMIT_CPU,32 if tool=='pdftocairo' else 12),
                       (resource.RLIMIT_FSIZE,9*1024**2),(resource.RLIMIT_CORE,0)]:
        resource.setrlimit(kind,(value,value))
    libc=c.CDLL(None)
    sec=c.CDLL('libseccomp.so.2')
    # Linux landlock API: deny writes, restrict file reads, run only the selected binary.
    abi=libc.syscall(444,0,0,1)
    if abi<3 or libc.prctl(38,1,0,0,0):
        raise RuntimeError('Landlock unavailable')
    mask=c.c_uint64((1<<15)-1)
    fd=libc.syscall(444,c.byref(mask),8,0)
    if fd<0:
        raise RuntimeError('ruleset unavailable')
    class PathRule(c.Structure):
        _pack_=1
        _fields_=[('rights',c.c_uint64),('fd',c.c_int32)]
    for name,rights in ([('/proc/self/fd/0',4)] if tool=='mutool' and os.path.isfile('/proc/self/fd/0') else [])+[('/usr/lib',13),('/usr/share',12),('/etc/fonts',12),('/var/cache/fontconfig',12),
                        ('/etc/ld.so.cache',4),('/usr/bin/'+tool,5),('/dev/null',4)]:
        if not os.path.exists(name):
            continue
        obj=os.open(name,os.O_PATH|os.O_CLOEXEC)
        if libc.syscall(445,fd,1,c.byref(PathRule(rights,obj)),0)!=0:
            raise RuntimeError('landlock add')
        os.close(obj)
    if libc.syscall(446,fd,0)!=0:
        raise RuntimeError('landlock restrict')
    os.close(fd)
    sec.seccomp_init.restype=c.c_void_p
    ctx=c.c_void_p(sec.seccomp_init(0x7fff0000))
    if not ctx.value:
        raise RuntimeError('seccomp init')
    for name in 'socket socketpair ptrace process_vm_readv process_vm_writev ioctl io_uring_setup bpf mount unshare kill pidfd_getfd keyctl add_key request_key'.split():
        sc=sec.seccomp_syscall_resolve_name(name.encode())
        if sc>=0 and sec.seccomp_rule_add(ctx,0x50000|errno.EPERM,sc,0):
            raise RuntimeError('seccomp add')
    if sec.seccomp_load(ctx):
        raise RuntimeError('seccomp load')

if __name__=='__main__':
    guard(sys.argv[1])
    os.execv('/usr/bin/'+sys.argv[1],sys.argv[1:])

