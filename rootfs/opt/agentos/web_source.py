"""One-use handoff from a regular browser tab to a local comparison."""
import secrets,time
from urllib.parse import urlsplit
import comparison

class Page:
    def __init__(self,desk,*,visible=False):
        v=desk.browser
        if not v or desk.current or (visible and not desk.sheet.get_mapped()):
            raise ValueError('请先在普通浏览器中打开公开网页')
        tools=desk.sheet.tools
        if v.is_loading() or tools.error_page() or not tools.committed:
            raise ValueError('请等网页加载完成，或打开其他页面')
        uri=v.get_uri() or ''
        u=urlsplit(uri)
        if u.scheme!='https' or '@' in u.netloc or not u.hostname or u.port not in (443,None):
            raise ValueError('仅支持公开 HTTPS 网页')
        self.url='https://'+u.hostname+(u.path or '/')
        comparison.validate(self.url)
        if '.' not in u.hostname or u.hostname.lower().rstrip('.').endswith(('.local','.localhost','.internal','.lan','.home')):
            raise ValueError('仅支持公开 HTTPS 网页')
        self.view=v
        self.uri=uri
        self.resource=v.get_main_resource()
        self.version=tools.committed
        self.deadline=time.monotonic()+180
        self.token=secrets.token_hex(16)
        self.clipped='?' in uri or '#' in uri
        self.reason=self.snapshot_problem()
        self.allowed=not self.reason
    def snapshot_problem(self):
        # The UI sees a fixed explanation only. Never relay a cookie, header or query string.
        if '?' in self.uri.split('#')[0]:return '原网址含查询参数，可能包含个人信息。'
        if not self.resource:return '浏览器没有保留这页的原始响应。'
        response=self.resource.get_response()
        if not response or response.get_status_code()!=200:return '网页未返回正常的页面响应。'
        if response.get_uri().split('#')[0]!=self.url or self.resource.get_uri().split('#')[0]!=self.url:
            return '页面地址已改变，请核对最终网址。'
        headers=response.get_http_headers()
        if not headers:return '浏览器无法核对网页的响应信息。'
        if headers.get_one('Content-Disposition'):return '网页指定了文件处理方式，无法按普通正文读取。'
        cache=(headers.get_one('Cache-Control') or '').lower()
        if 'no-store' in cache or 'private' in cache:return '网站要求不存储此页，或将其标记为私人内容。'
        if headers.get_one('Set-Cookie'):return '网页设置了 Cookie，内容可能与当前会话有关。'
        if response.get_content_length()>1048576:return '网页超过 1 MiB 的快照大小限制。'
        typ=(headers.get_one('Content-Type') or '').lower().replace(' ','').replace('"','')
        if typ not in ('text/html','text/html;charset=utf-8','text/html;charset=utf8'):
            return '只支持 HTML 正文，声明编码时须使用 UTF-8。'
        ok,_,errors=self.view.get_tls_info()
        if not ok or errors:return '无法确认网页的安全连接。'
        return ''
    def eligible(self):
        return not self.snapshot_problem()
    def offer(self):
        value=dict(url=self.url,token=self.token,clipped=self.clipped,snapshot=self.allowed)
        if self.reason:value['snapshotReason']=self.reason
        return value
    def check(self,desk,d):
        if (self.token!=d.get('token') or self.url!=d.get('url') or time.monotonic()>self.deadline
            or self.view is not desk.browser or desk.current or self.view.get_uri()!=self.uri
            or self.view.is_loading() or self.resource!=self.view.get_main_resource()
            or desk.sheet.tools.error_page() or self.version!=desk.sheet.tools.committed):
            raise ValueError('页面已变化或确认已过期，请回到网页重新选择')
    def use(self,desk,d,session,pool,finish,fail):
        self.check(desk,d)
        if d.get('mode')=='address':
            if not d.get('id'):raise ValueError('请选择要补充的任务')
            args=dict(action='add',url=self.url,id=d['id'],revision=d.get('revision'))
            pool.submit(session.dispatch,'comparison',args).add_done_callback(finish)
            return
        if d.get('mode')!='snapshot' or not self.allowed or d.get('allow') is not True or not self.eligible():
            raise ValueError('当前网页不能读取快照，请只添加公开网址')
        if d.get('id'):
            previous=session.comparison_tasks().handle(dict(action='get',id=d['id']))
            if len(previous['log'])!=d.get('revision') or previous['phase'] in ('done','reading','writing'):
                raise ValueError('任务已变化，请重新选择')
        def received(resource,result):
            try:
                data=resource.get_data_finish(result)
                self.check(desk,d)
                if not data or len(data)>1048576:raise ValueError('只支持 1 MiB 以内的静态正文')
                pool.submit(session.comparison_tasks().import_page,d,self.url,bytes(data),self.version[1]).add_done_callback(finish)
            except ValueError as e:fail(str(e))
            except Exception:fail('未能读取本页，请重新打开网页')
        self.resource.get_data(None,received)
