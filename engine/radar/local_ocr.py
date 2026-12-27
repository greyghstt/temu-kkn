"""Offline Latin PP-OCRv5, constrained images and single-threaded CPU inference."""
import io, os, subprocess
from pathlib import Path

_ENGINE = None
def transcribe(raw: bytes) -> str:
    if not raw or len(raw)<20 or len(raw)>24*1024*1024 or not raw.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')):
        raise ValueError('Expected bounded PNG/JPEG')
    global _ENGINE
    import cv2
    import numpy as np
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    cv2.setNumThreads(1)
    with Image.open(io.BytesIO(raw),formats=['PNG','JPEG']) as image:
        if image.width*image.height>20000000:
            raise ValueError('Pixel limit')
        image.thumbnail((2000,2200))
        frame=np.asarray(image.convert('RGB'))[:,:,::-1].copy()
    if _ENGINE is None:
        _ENGINE=RapidOCR(rec_model_path=str(Path(__file__).resolve().parents[1]/".ocr"/"latin.onnx"),intra_op_num_threads=1,inter_op_num_threads=1)
    rows,_=_ENGINE(frame)
    return '\n'.join(t.strip() for _,t,score in (rows or []) if score>=0.55 and t.strip())

def isolated(raw):
    py=Path(__file__).resolve().parents[1]/'.ocr/bin/python'
    result=subprocess.run([str(py),'-I',__file__],input=raw,capture_output=True,
        timeout=80,check=True,env={'PATH':'/usr/bin','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
    return result.stdout.decode().strip()
if __name__=='__main__':
    import sys
    print(transcribe(sys.stdin.buffer.read(24*1024*1024+1)))
