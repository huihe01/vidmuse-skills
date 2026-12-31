"""Local checks, category routing and six-second output; no network."""
import argparse
import json
import re
import shutil
import subprocess as sp
import sys
from pathlib import Path as P
from fractions import Fraction
from hashlib import sha256

LIB=P(__file__).resolve().parents[1]/"references"/"知识库"
def require(ok,msg):
    if not ok:
        raise SystemExit(msg)
def read(p):
    return P(p).read_text(encoding="utf-8-sig")
def digest(p):
    return sha256(P(p).read_bytes()).hexdigest()
def inspect(p, image=False):
    p=P(p)
    require(p.is_file() and p.stat().st_size,"文件不存在或为空 "+p.name)
    if image:
        with p.open("rb") as f: header=f.read(12)
        require(header.startswith((b"\xff\xd8\xff",b"\x89PNG\r\n\x1a\n")) or (header[:4]==b"RIFF" and header[8:]==b"WEBP"),"图片仅支持 JPEG、PNG 或 WebP")
    else:
        with p.open("rb") as f: header=f.read(12)
        require(header[4:8]==b"ftyp","请使用本地 MP4 或 MOV 文件。")
    out=sp.check_output(["ffprobe","-v","error","-protocol_whitelist","file","-show_streams","-of","json",str(p.resolve())])
    s=json.loads(out)["streams"]
    require(len(s)==1 and s[0]["codec_type"]=="video","需要单路无声视频或单张图片。")
    a=s[0]
    require(not any(d.get("rotation",0) for d in a.get("side_data_list",[])) and not int(a.get("tags",{}).get("rotate",0)),"请先按实际方向规范化素材。")
    require(a.get("sample_aspect_ratio","1:1") in ("N/A","1:1","0:1"),"请先处理非方形像素。")
    sp.run(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file","-i",str(p.resolve()),"-f","null","-"],check=True)
    return a
def portrait(s):
    return s["width"]*16==s["height"]*9
def library(category):
    alias=json.loads(read(LIB/"品类别名.json"))
    common=LIB/"通用、空镜视觉美学与道具选择.md"
    out=[common]
    for file in sorted(LIB.glob("*.md")):
        key=re.sub(r"^\d+、","",file.stem)
        if file!=common and category.strip() in [key,*alias.get(key,[])]:
            out.append(file)
    require(len(out)<=2,"多个品类同时匹配，先按商品资料澄清。")
    return out
def doctor():
    require(sys.version_info>=(3,9),"需要 Python 3.9 或更高版本。")
    for cmd in ["ffmpeg","ffprobe"]:
        require(shutil.which(cmd),"缺少 "+cmd+"，请安装 FFmpeg 并加入 PATH。")
        sp.run([cmd,"-version"],check=True,stdout=sp.DEVNULL)
    require(b"libx264 " in sp.check_output(["ffmpeg","-v","error","-encoders"]),"FFmpeg 缺少 libx264。")
    for name in ["纯牛奶","酸奶"]:
        files=library(name)
        require(len(files)==2 and all(read(p).strip() for p in files),"随包知识库不完整。")
    print("本地依赖和知识库可用。未读取密钥，未联网。")
def export(start):
    src=P("raw.mp4")
    s=inspect(src)
    require(start>=0 and float(s.get("duration",0))+0.0001>=start+6,"可用内容不足六秒，禁止慢放或定格补时。")
    w,h=s["width"],s["height"]
    k=min(w//18,h//32)
    W,H=18*k,32*k
    require(W*H>=w*h*.94,"裁切过多，先检查视频画幅。")
    final=P("clip.mp4")
    require(not final.exists(),"该镜已有成片，未覆盖。")
    tmp=P("export.part.mp4")
    sp.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(src),"-ss",str(start),"-t","6","-vf",f"crop={W}:{H},setsar=1,fps=24","-frames:v","144","-map_metadata","-1","-an","-c:v","libx264","-crf","15","-pix_fmt","yuv420p","-movflags","+faststart",str(tmp)],check=True)
    q=inspect(tmp)
    require(portrait(q) and Fraction(q["duration"])==6 and int(q["nb_frames"])==144 and Fraction(q["avg_frame_rate"])==24,"导出规格未通过。")
    tmp.replace(final)
    print("已校验 9:16、静音、6 秒。仍须按动作节点目检。")

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest="mode",required=True)
    sub.add_parser("doctor")
    sub.add_parser("rules").add_argument("category")
    sub.add_parser("export").add_argument("--start",type=float,default=0)
    a=cli.parse_args()
    if a.mode=="doctor":doctor()
    elif a.mode=="export":export(a.start)
    else:
        files=library(a.category)
        for p in files:print(p.name,read(p),sep="\n")
        if len(files)==1:print("无精确匹配的专库，按通用规则和已知商品事实处理。")
