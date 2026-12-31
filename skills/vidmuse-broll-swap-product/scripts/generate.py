"""One folder per shot. Only explicit image/video commands can make a paid request."""
import base64
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path as P
from hashlib import sha256
sys.path.insert(0,str(P(__file__).resolve().parent))
from media import read, require, digest, inspect, portrait, library

SERVICES={"ark":("https://ark.cn-beijing.volces.com/api/v3/","ARK_API_KEY"),
          "minimax":("https://api.minimax.cn/v2/","MINIMAX_API_KEY")}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
def request(provider,path,body=None):
    base,field=SERVICES[provider]
    require(os.environ.get(field),"请使用本技能的 load_video_keys.py 启动。")
    req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization":"Bearer "+os.environ[field],"Content-Type":"application/json"})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=360) as r:
        return json.load(r)
def download(url):
    require(isinstance(url,str) and url.startswith("https://"),"结果链接不可用。")
    with urllib.request.urlopen(url,timeout=180) as stream:
        return stream.read()
def uri(p):
    data=P(p).read_bytes()
    if data.startswith(b"\xff\xd8\xff"):kind="image/jpeg"
    elif data.startswith(b"\x89PNG"):kind="image/png"
    elif data[:4]==b"RIFF" and data[8:12]==b"WEBP":kind="image/webp"
    elif data[4:8]==b"ftyp":kind="video/mp4"
    else:raise SystemExit("输入格式不可用。")
    return "data:"+kind+";base64,"+base64.b64encode(data).decode()
def path(name):
    p=P(name)
    require(p.name==name and not p.is_symlink() and p.is_file() and p.resolve().parent==P.cwd(),"只能使用已核对并复制到本镜目录的普通文件。")
    return p
def check():
    d=json.loads(read(path("plan.json")))
    for key in ("产品图","品类","镜号","原片时间","首帧描述","动作时间线","运镜","商品核对","品类应用","平台"):
        require(isinstance(d.get(key),str) and d[key].strip(),"缺少内容 "+key)
    require(d["平台"] in SERVICES and d["镜号"].isdigit(),"平台或镜号格式不正确。")
    require(d.get("预演通过") is True,"动作或素材未通过预演。")
    refs=[path(d["产品图"])]
    if d.get("构图图"):refs.append(path(d["构图图"]))
    require(len({digest(p) for p in refs})==len(refs),"构图图不能直接使用同一张商品图。")
    for p in refs:inspect(p,True)
    if d["平台"]=="minimax":
        p=path("motion.mp4")
        v=inspect(p)
        require(portrait(v) and 3<=float(v["duration"])<=15,"动作参考需为 9:16、3 至 15 秒的独立无声片段。短镜改用方舟首帧模式。")
    rules=library(d["品类"])
    files=[*refs,path("plan.json"),*rules]
    if d["平台"]=="minimax":files.append(p)
    sig=sha256("".join(digest(f) for f in files).encode()).hexdigest()
    return d,refs,sig
def body(stage,provider):
    d,refs,sig=check()
    common="9:16竖屏，严格保持目标商品包装和真实形状，不加字幕、水印或新道具。"+d["商品核对"]+"。"+d["品类应用"]
    if stage=="image":
        require(provider=="ark","生图使用方舟。")
        control="图二仅参考位置、手势和场景，重建遮挡区域。" if len(refs)>1 else ""
        payload=dict(model="doubao-seedream-5-0-pro-260628",image=[uri(p) for p in refs],
            prompt="图一是唯一商品外观依据。"+control+common+"。拍一张真实的动作起始照片。"+d["首帧描述"],
            size="1440x2560",watermark=False,response_format="url")
        return "images/generations",payload,sig
    require(provider==d["平台"],"所选平台与本镜计划不同。")
    first=path("first.img")
    require(portrait(inspect(first,True)),"首帧须为正向 9:16。")
    require(read(path("image.ok"))==sig+" "+digest(first),"首帧或原料已变化。")
    review=json.loads(read(path("review.json")))
    require(review.get("核对通过") is True and review.get("首帧摘要")==digest(first) and str(review.get("目检记录","")).strip(),"请核对实际首帧、商品、构图和道具。")
    prompt="正常速度实拍，起手立即发力，动作干脆连续。以图一为开场画面。"+common+"。"+d["动作时间线"]+"。"+d["运镜"]+"。一镜到底，六秒静音，不重复动作，不慢放，不定格。"
    image=dict(type="image_url",image_url=dict(url=uri(first)),role="first_frame")
    if provider=="minimax":
        image["role"]="reference_image"
        motion=dict(type="video_url",role="reference_video",video_url=dict(url=uri("motion.mp4")))
        text=dict(type="text",text=prompt+"视频一仅用于参照动作、节奏和机位。包装、颜色与清晰度以图一为准。")
        return "video_generation",dict(model="MiniMax-H3",duration=6,resolution="768P",ratio="9:16",generate_audio=False,content=[text,motion,image]),sig
    return "contents/generations/tasks",dict(model="doubao-seedance-2-5-flash-261115",duration=6,generate_audio=False,resolution="720p",watermark=False,content=[dict(type="text",text=prompt),image]),sig

def run(stage,provider):
    dest=P("first.img" if stage=="image" else "raw.mp4")
    sent=P(stage+".sent")
    task=P("video.id")
    if dest.exists():
        print("已有结果，未提交。")
        return
    endpoint,payload,sig=body(stage,provider)
    token=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    if not sent.exists():
        with sent.open("x",encoding="ascii") as f:f.write(token)
        result=request(provider,endpoint,payload)
        if stage=="image":
            raw=download(result["data"][0]["url"])
            tmp=P("first.part")
            tmp.write_bytes(raw)
            require(portrait(inspect(tmp,True)),"返回图画幅不合格，停止该镜。")
            require(all(digest(tmp)!=digest(p) for p in check()[1]),"返回图与输入相同，停止该镜。")
            tmp.replace(dest)
            P("image.ok").write_text(sig+" "+digest(dest),encoding="ascii")
            print("已取得首帧。请目检后填写 review.json。首帧摘要",digest(dest))
            return
        ident=str(result.get("task_id" if provider=="minimax" else "id") or "")
        require(re.fullmatch("[A-Za-z0-9_-]+",ident),"未收到有效任务编号。请先在平台核实，禁止重发。")
        with task.open("x",encoding="ascii") as f:f.write(ident)
    require(read(sent)==token,"原任务输入已改变，禁止重复提交。")
    require(stage=="video" and task.exists(),"提交结果未知或任务失败，请核实，禁止重发。")
    ident=read(task)
    require(re.fullmatch("[A-Za-z0-9_-]+",ident),"原任务编号无效。")
    for i in range(90):
        if provider=="minimax":
            state=request(provider,"query/video_generation/"+ident)["task"]
        else:
            state=request(provider,"contents/generations/tasks/"+ident)
        status=state["status"]
        if status=="succeeded":
            result=state["content"]
            tmp=P("raw.part")
            tmp.write_bytes(download(result["url" if provider=="minimax" else "video_url"]))
            inspect(tmp)
            tmp.replace(dest)
            print("已取回视频，待逐镜检查。")
            return
        require(status in ("created","submitted","queued","processing","running","pending"),"任务未成功，停止该镜。未自动重做。")
        time.sleep(8)
    raise SystemExit("任务尚未结束，原目录使用相同命令续查。")

if __name__=="__main__":
    try:
        stage=sys.argv[1]
        if stage=="check":
            d,refs,sig=check()
            print("镜头输入检查通过，尚未联网。",d["镜号"],d["平台"],len(refs))
        else:
            require(stage in ("image","video"),"未知阶段。")
            provider=sys.argv[2]
            require(os.environ.get(SERVICES[provider][1]),"须由 load_video_keys.py 启动。")
            run(stage,provider)
    except urllib.error.HTTPError as e:
        sys.exit(f"模型请求失败 (HTTP {e.code})。请核对权限和任务状态，未自动重发。")
    except Exception as e:
        sys.exit("处理失败 ("+type(e).__name__+")。检查本镜输入和提交记录，勿删除提交标记。")
