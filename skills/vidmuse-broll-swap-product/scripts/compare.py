"""Original on the left, approved clip on the right, with a silent six-second timeline."""
import argparse
from pathlib import Path
import subprocess as sp
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from media import inspect,require,portrait

def compare(src,start,end):
    src=Path(src).resolve()
    require(src.is_file() and 0<=start<end and end-start<=6.0001,"指定本镜不超过 6 秒的有效原片区间。")
    require(not Path("compare.mp4").exists(),"已有对比片，未覆盖。")
    s=inspect("clip.mp4")
    require(portrait(s) and float(s["duration"])==6,"成片需为 6 秒竖屏。")
    tmp=Path("compare.part.mp4")
    graph=("[0:v]setpts=PTS-STARTPTS,fps=24,scale=540:960:force_original_aspect_ratio=decrease:force_divisible_by=2,"
           "pad=540:960:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=6[l];"
           "[1:v]setpts=PTS-STARTPTS,fps=24,scale=540:960,setsar=1[r];"
           "[l][r]hstack=shortest=1,drawbox=x=539:y=0:w=2:h=960:color=black:t=fill[out]")
    sp.run(["ffmpeg","-v","error","-nostdin","-y","-ss",str(start),"-t",str(end-start),"-protocol_whitelist","file","-i",str(src),
            "-i","clip.mp4","-filter_complex",graph,"-map","[out]","-frames:v","144","-an","-map_metadata","-1",
            "-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18","-movflags","+faststart",str(tmp)],check=True)
    check=inspect(tmp)
    require(check["width"]==1080 and check["height"]==960 and int(check["nb_frames"])==144 and float(check["duration"])==6,"对比视频时长或尺寸不合格。")
    tmp.replace("compare.mp4")
    print("左侧原片，短片段结束后保留尾帧。右侧复刻片全程正常播放。")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("start",type=float)
    p.add_argument("end",type=float)
    a=p.parse_args()
    compare(a.source,a.start,a.end)
