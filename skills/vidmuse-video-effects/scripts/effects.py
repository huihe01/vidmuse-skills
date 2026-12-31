#!/usr/bin/env python3
"""VidMuse 视频特效 HTTP 客户端。Python 3.9+，仅使用标准库。"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

AUTH = Path(__file__).resolve().parents[2] / "vidmuse-auth" / "scripts"
HOST = "vidmuse-api-stg.huiheoa.com"
PORT = 9100
BASE = f"https://{HOST}:{PORT}/api/v1/effects"
TOKEN = None


def access_token(active):
    if os.getenv("VIDMUSE_EFFECTS_URL") or os.getenv("VIDMUSE_EFFECTS_TOKEN"):
        raise ValueError("请移除旧版特效地址和令牌配置，确认使用 STG 后再运行")
    if not (AUTH / "vidmuse_auth.py").is_file():
        raise ValueError("请在同级目录安装 vidmuse-auth")
    sys.path.insert(0, str(AUTH))
    import vidmuse_auth as auth
    if (auth.HOST, auth.PORT) != (HOST, PORT):
        raise ValueError("vidmuse-auth 与特效服务的 STG 地址不一致")
    return auth.access_token(active=active)


class ChineseParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs['add_help'] = False
        super().__init__(*args, **kwargs)
        self._positionals.title = '位置参数'
        self._optionals.title = '选项'
        self.add_argument('-h', '--help', action='help', help='显示中文使用说明')

    def format_help(self):
        return super().format_help().replace('usage: ', '用法：', 1)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def emit(value):
    text = json.dumps(value, ensure_ascii=False, indent=2)
    if TOKEN:
        text = text.replace(TOKEN, '[已隐藏]')
    print(re.sub(r'(hf_key|hf_open)=[^&" \s]+', r'\1=[已隐藏]', text), flush=True)


def request(path, method='GET', body=None):
    global TOKEN
    if not path.startswith('/v1/'):
        raise ValueError('无效的特效 API 路径')
    if TOKEN is None:
        TOKEN = access_token(active=method != 'GET')
    headers = {'Accept': '*/*', 'Authorization': 'Bearer ' + TOKEN}
    if body is not None:
        if isinstance(body, bytes):
            headers['Content-Type'] = 'application/octet-stream'
        else:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(body, ensure_ascii=False).encode()
    req = Request(BASE + path[3:], data=body, headers=headers, method=method)
    opener = build_opener(NoRedirect(), ProxyHandler({}))
    return opener.open(req, timeout=60)


def api(*args):
    with request(*args) as response:
        return json.load(response)


def ident(value):
    if not re.fullmatch('[a-f0-9-]{36}', value):
        raise ValueError('请传入完整的项目或任务 ID')
    return value


def remote(path):
    if any(not part or part.startswith('.') or '\\' in part for part in path.split('/')):
        raise ValueError('请使用项目内的相对文件路径')
    return quote(path, safe='/')


def download(url, dest, force, expected=None):
    dest = Path(dest)
    if dest.exists() and not force:
        raise ValueError('文件已存在，换一个路径或确认后传 --force')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            with request(url) as response:
                shutil.copyfileobj(response, f)
                size = response.headers.get('Content-Length')
            if not f.tell() or (size and int(size) != f.tell()) or (expected is not None and expected != f.tell()):
                raise ValueError('下载不完整')
            f.close()
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return str(dest.resolve())


def task(tid, args):
    path = '/v1/tasks/' + ident(tid)
    deadline = time.monotonic() + args.timeout
    last = None
    while True:
        data = api(path)
        if data['status'] not in ('queued', 'running') or args.cmd == 'status':
            break
        if time.monotonic() >= deadline:
            emit({'任务': tid, '提示': '等待超时，任务仍在服务端，请用 wait 继续查询'})
            return 2
        state = (data['status'], data['progress'])
        if state != last:
            print(tid, '排队中' if state[0]=='queued' else '执行中', str(state[1])+'%', file=sys.stderr)
            last = state
        time.sleep(1)
    if data['status'] in ('failed', 'cancelled'):
        emit(data)
        return 1
    result = data.get('result') or {}
    if args.out and data['status'] == 'complete':
        saved = []
        for url in result.get('files', []):
            if not url.startswith(path + '/files/'):
                raise ValueError('返回的文件不属于当前任务')
            filename = url[len(path + '/files/'):]
            expected = result['bytes'] if data['kind'] == 'render' else None
            saved.append(download(path + '/files/' + remote(filename), Path(args.out) / filename, args.force, expected))
        data['本地文件'] = saved
        if saved and args.cleanup and data['kind'] in ('snapshot', 'render'):
            try:
                api('/v1/projects/' + ident(data['projectId']), 'DELETE')
                data['项目已清理'] = True
            except (OSError, ValueError):
                data['提示'] = '下载成功，未确认清理，闲置一小时后自动回收'
    emit(data)
    if data['kind'] in ('lint', 'check') and data['status'] == 'complete':
        if result.get('ok') is not True or result.get('browserSkipped'):
            return 1
    return 0


def parser():
    p = ChineseParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True, title='操作')
    def add(name, title, *args):
        s = sub.add_parser(name, help=title, description=title)
        for x in args:
            s.add_argument(x,help={'project':'项目 ID','id':'任务 ID','html':'本地 HTML 文件','name':'组件名称','local':'本地路径','path':'项目内相对路径'}[x])
        return s
    add('health', '检查服务状态和队列')
    cat = add('catalog', '按英文关键词、标签或类型检索组件')
    cat.add_argument('query', nargs='?', default='')
    cat.add_argument('--type', choices=['block', 'component'])
    cat.add_argument('--tag')
    add('detail', '查看组件清单及变量', 'name')
    add('projects', '列出项目')
    add('create', '用本地 HTML 新建项目', 'html')
    add('cleanup', '删除整个临时项目及其所有结果', 'project')
    add('info', '列出项目文件', 'project')
    add('install', '从服务端组件库安装', 'project', 'name')
    add('put', '上传本地文件到指定项目路径', 'project', 'local', 'path')
    add('get', '取回源码或素材', 'project', 'path', 'local').add_argument('--force', action='store_true')
    add('preview', 'STG 请使用 snapshot', 'project')
    add('close', '仅本机 Studio 支持', 'project')
    add('cancel', '取消任务', 'id')
    commands = {}
    for name, title in [('lint','静态检查'),('check','浏览器综合检查'),('snapshot','截图和审查图'),
                        ('render','渲染视频'),('wait','等待并取回结果'),('status','查询一次任务状态')]:
        job = name in ('wait','status')
        s = commands[name] = add(name, title, 'id' if job else 'project')
        if not job:
            s.add_argument('--async', dest='background', action='store_true', help='提交后立即返回任务 ID')
        s.add_argument('--timeout', type=int, default=960, help='等待秒数')
        if name in ('wait','snapshot','render'):
            s.add_argument('--cleanup', action='store_true', help='全部下载成功后删除整个临时项目及所有任务')
            s.add_argument('--out', help='下载结果到目录')
            s.add_argument('--force', action='store_true', help='允许覆盖同名文件')
    g = commands['snapshot'].add_mutually_exclusive_group()
    g.add_argument('--at', help='逗号分隔的秒数')
    g.add_argument('--review', action='store_true')
    r = commands['render']
    r.add_argument('--composition', help='项目内的 HTML 路径')
    r.add_argument('--format', choices=['mp4','webm','mov','gif'], default='mp4')
    r.add_argument('--quality', choices=['draft','standard','high'], default='standard')
    r.add_argument('--fps', type=int, default=30)
    r.add_argument('--variables', help='变量 JSON 文件路径')
    p.set_defaults(out=None, force=False, cleanup=False)
    return p


def main():
    a = parser().parse_args()
    cmd = a.cmd
    if a.cleanup and not a.out:
        raise ValueError('--cleanup 需要同时指定 --out')
    projects = '/v1/projects'
    if hasattr(a, 'project'):
        root = projects + '/' + ident(a.project)
    if cmd == 'health':
        emit(api('/v1/health'))
    elif cmd == 'catalog':
        emit(api('/v1/catalog?' + urlencode({k:v for k,v in (('q',a.query),('tag',a.tag),('type',a.type)) if v})))
    elif cmd == 'detail':
        emit(api('/v1/catalog/' + remote(a.name)))
    elif cmd == 'projects':
        emit(api(projects))
    elif cmd == 'create':
        emit(api(projects, 'POST', {'html':Path(a.html).read_text(encoding='utf8')}))
    elif cmd == 'cleanup':
        emit(api(root, 'DELETE'))
    elif cmd == 'info':
        emit(api(root))
    elif cmd == 'install':
        emit(api(root+'/components/'+remote(a.name), 'POST'))
    elif cmd == 'put':
        file = Path(a.local)
        if file.stat().st_size > 64*1024*1024:
            raise ValueError('文件超过单次 64 MiB 限制')
        emit(api(root+'/files/'+remote(a.path), 'PUT', file.read_bytes()))
    elif cmd == 'get':
        emit({'本地文件':download(root+'/files/'+remote(a.path),a.local,a.force)})
    elif cmd in ('preview', 'close'):
        raise ValueError('STG 不开放本机 Studio，请用 snapshot 预览')
    elif cmd == 'cancel':
        emit(api('/v1/tasks/'+ident(a.id)+'/cancel','POST'))
    elif cmd in ('status','wait'):
        return task(a.id,a)
    else:
        body = {}
        if cmd == 'snapshot':
            body = {'review':True} if a.review else {'times':[float(v) for v in (a.at or '0').split(',')]}
        if cmd == 'render':
            body = {'quality':a.quality,'format':a.format,'fps':a.fps}
            if a.composition:
                body['composition'] = a.composition
            if a.variables:
                body['variables'] = json.loads(Path(a.variables).read_text(encoding='utf8'))
        if a.background and a.out:
            raise ValueError('异步提交后请用 wait 任务ID --out 目录 下载')
        result = api(root+'/'+cmd,'POST',body)
        if a.background:
            emit(result)
        else:
            print('任务 ID',result['id'],file=sys.stderr,flush=True)
            return task(result['id'],a)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except HTTPError as e:
        hints = {401:'请在终端通过 vidmuse-auth/scripts/auth.py login 重新登录 STG',403:'请确认当前企业和工作台权限',404:'资源不存在或无权访问，health 失败请检查 STG 网关',503:'服务暂不可用，请稍后查询',
                 409:'项目使用中或文件冲突，请稍后检查',413:'上传内容过大',429:'队列或预览已满，稍后重试'}
        emit({'HTTP':e.code,'提示':hints.get(e.code,'请检查参数、服务状态及任务结果')})
        sys.exit(1)
    except (URLError, TimeoutError):
        sys.exit('无法连接服务或请求超时。先检查 health，核实是否已提交后再重试。')
    except (KeyError, OSError):
        sys.exit('请检查本地文件、权限和服务响应格式。')
    except ValueError as e:
        sys.exit('操作失败：'+str(e))
