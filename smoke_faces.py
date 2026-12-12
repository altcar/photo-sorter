"""Smoke test: can facenet-pytorch fetch its local MTCNN/ArcFace weights?"""
from facenet_pytorch import InceptionResnetV1, MTCNN
from PIL import Image

im = Image.new("RGB", (320, 320), (120, 130, 140))
m = MTCNN(keep_all=True)
print("MTCNN loaded", flush=True)
print("detect:", m.detect(im), flush=True)
net = InceptionResnetV1(pretrained="vggface2").eval()
print("InceptionResnetV1 loaded", flush=True)
