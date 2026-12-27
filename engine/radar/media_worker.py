import sys,json
from pathlib import Path
from PIL import Image
Image.MAX_IMAGE_PIXELS=16000000
p=Path(sys.argv[1])
with Image.open(p) as im:
    if im.format not in ("PNG","JPEG") or im.width*im.height>16000000:raise ValueError("Invalid image")
    im.load();size=im.size
    try:
        import zxingcpp
        vals=[x.text for x in zxingcpp.read_barcodes(im) if x.text and len(x.text)<=2048]
        decoder="zxingcpp"
    except ImportError:
        vals=[];decoder="unavailable"
print(json.dumps({"width":size[0],"height":size[1],"qr_values":vals[:20],"decoder":decoder},ensure_ascii=False))
