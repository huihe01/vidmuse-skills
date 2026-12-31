"""Exercise the local media pipeline and both job state machines with offline fixtures."""
from pathlib import Path as P
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json, os, sys, subprocess as sp, shutil
sys.path.insert(0,str(P(__file__).resolve().parent))
import generate as g
import media as m

def verify(x):
    if not x:raise RuntimeError("检查未通过")
def blocked(call):
    try:call()
    except SystemExit:return
    raise RuntimeError("本应被拦截")
def write(name,content):
    P(name).write_text(json.dumps(content,ensure_ascii=False),encoding="utf-8")
def make(*args):
    sp.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i",*args],check=True)
def test():
    m.doctor()
    for cat,target in [("零乳糖牛奶","纯牛奶"),("发酵乳","酸奶")]:
        found=m.library(cat)
        verify(len(found)==2 and target in found[1].name)
    verify(len(m.library("酸奶味饼干"))==1)
    make("testsrc2=s=160x160:d=1","-frames:v","1","product.png")
    make("color=c=yellow:s=108x192:d=1","-frames:v","1","guide.jpg")
    make("testsrc2=s=108x192:d=1","-frames:v","1","fixture.jpg")
    make("testsrc2=s=108x192:r=24:d=3.5","-c:v","libx264","-an","motion.mp4")
    make("testsrc2=s=220x384:r=24:d=6.583333","-c:v","libx264","-an","fixture.mp4")
    plan={"产品图":"product.png","构图图":"guide.jpg","平台":"minimax","品类":"纯牛奶","镜号":"001",
          "原片时间":"0–3.5 秒","首帧描述":"一瓶牛奶靠左","动作时间线":"0 到 6 秒平移经过瓶身","运镜":"向右",
          "商品核对":"瓶身未打开","品类应用":"保留包装与轮廓","预演通过":True}
    write("plan.json",plan)
    g.check()
    blocked(lambda:g.body("video","minimax"))
    write("plan.json",dict(plan,预演通过=False))
    blocked(g.check)
    write("plan.json",plan)
    submissions=[]
    def fake(provider,route,payload=None):
        if payload:
            submissions.append(route)
            if route=="images/generations":
                verify(len(payload["image"])==2)
                return {"data":[{"url":"mock-image"}]}
            verify(payload["duration"]==6 and not payload["generate_audio"])
            if provider=="minimax":
                verify([a["role"] for a in payload["content"][1:]]==["reference_video","reference_image"])
                return {"task_id":"offline"}
            verify(payload["content"][-1]["role"]=="first_frame")
            return {"id":"offline"}
        if fail[0]:
            fail[0]=False
            raise TimeoutError
        state={"status":"succeeded","content":{"url":"mock-video","video_url":"mock-video"}}
        return {"task":state} if provider=="minimax" else state
    def fixture(url):
        return P({"mock-image":"fixture.jpg","mock-video":"fixture.mp4"}[url]).read_bytes()
    fail=[True]
    for provider in ["minimax","ark"]:
        work=P(provider)
        work.mkdir()
        for file in ["product.png","guide.jpg","motion.mp4","fixture.mp4","fixture.jpg"]:
            shutil.copyfile(file,work/file)
        os.chdir(work)
        write("plan.json",dict(plan,平台=provider))
        with patch.object(g,"request",fake),patch.object(g,"download",fixture):
            g.run("image","ark")
            blocked(lambda:g.body("video",provider))
            write("review.json",{"核对通过":True,"首帧摘要":m.digest("first.img"),"目检记录":"离线测试样本"})
            shutil.copyfile("product.png","first.img")
            blocked(lambda:g.body("video",provider))
            shutil.copyfile("fixture.jpg","first.img")
            if provider=="minimax":
                try:g.run("video",provider)
                except TimeoutError:pass
                else:raise RuntimeError("未模拟中断")
            g.run("video",provider)
            g.run("video",provider)
            g.run("image","ark")
            verify(len(submissions)==(2 if provider=="minimax" else 4))
            m.export(0)
            blocked(lambda:m.export(0))
            shutil.copyfile("motion.mp4","raw.mp4")
            blocked(lambda:m.export(0))
        os.chdir("..")
    P("image.sent").write_text("unknown")
    with patch.object(g,"request",side_effect=RuntimeError("触发重复请求")):
        blocked(lambda:g.run("image","ark"))

if __name__=="__main__":
    orig=P.cwd()
    with TemporaryDirectory(prefix="broll-test-") as d:
        try:
            os.chdir(d)
            with patch("socket.socket.connect",side_effect=RuntimeError("离线自测禁止联网")):
                test()
        finally:os.chdir(orig)
    print("离线自测通过。含选库、素材检查、模拟两种视频请求、中断续查、防重复和成片规格。未验证模型权限或生成质量。")
