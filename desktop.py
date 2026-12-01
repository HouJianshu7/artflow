"""Optional ArtFlow native windows. Business mutations stay in the HTTP service."""
import argparse
import os
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PySide6.QtCore import QFile,QIODevice,QObject,Qt,QTimer,QUrl,Signal,Slot,QLockFile,QRect
from PySide6.QtGui import QDesktopServices,QIcon,QColor,QPainter,QPixmap,QFont
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSystemTrayIcon,QMenu,QFileDialog,QMessageBox,QSizeGrip
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebChannel import QWebChannel
from desktop_state import DesktopState,KINDS,visible_geometry

ROOT=Path(__file__).resolve().parent
NAMES={'chat':('Assistant','创作助手'),'notes':('Creative notes','创作备忘'),'versions':('Versions','作品版本'),'references':('Image references','图片参考'),'dock':('ArtFlow','ArtFlow')}

class Backend:
    def __init__(self,port,data):self.port=port;self.data=Path(data).resolve();self.process=None;self.log=None;self.url=f'http://127.0.0.1:{port}'
    def health(self):
        try:
            with urllib.request.urlopen(self.url+'/api/health',timeout=1) as response:
                value=json.load(response)
                return value.get('application')=='ArtFlow' and value.get('desktop_widgets')==2 and value.get('storage_id')==hashlib.sha256(os.path.normcase(str(self.data)).encode()).hexdigest()
        except (OSError,ValueError):return False
    def start(self):
        if self.health():return
        # Never kill or replace an existing service on this port.
        import socket
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',self.port))==0:raise RuntimeError('This port is in use by an older or different service. Restart ArtFlow, or choose --port 8767.')
        self.data.mkdir(parents=True,exist_ok=True);self.log=(self.data/'desktop-server.log').open('a',encoding='utf-8')
        self.process=subprocess.Popen([sys.executable,str(ROOT/'app.py'),'--port',str(self.port),'--data-dir',str(self.data)],cwd=ROOT,stdout=self.log,stderr=self.log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(50):
            if self.health():return
            if self.process.poll() is not None:break
            time.sleep(.1)
        self.stop();raise RuntimeError('ArtFlow could not start. See desktop-server.log.')
    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=5)
        if self.log:self.log.close();self.log=None

class Bridge(QObject):
    changed=Signal(str)
    def __init__(self,host,kind,parent=None):super().__init__(parent);self.host=host;self.kind=kind
    @Slot(result=str)
    def context(self):return json.dumps(self.host.session.snapshot())
    @Slot(result=bool)
    def acquire(self):
        success=self.host.session.acquire(self.kind)
        if success:self.host.broadcast()
        return success
    @Slot()
    def release(self):
        if self.host.session.release(self.kind):self.host.broadcast()
    @Slot(str,result=bool)
    def selectProject(self,pid):
        if pid and not re.fullmatch('[a-f0-9]{32}',pid):return False
        success=self.host.session.select(self.kind,pid)
        if success:self.host.broadcast()
        return success
    @Slot(str)
    def setLanguage(self,language):
        if language in ('en','zh') and language!=self.host.session.language:
            self.host.session.language=language;self.host.session.save();self.host.relabel();self.host.broadcast()
    @Slot(str)
    def openPanel(self,kind):
        if kind in KINDS:self.host.open_panel(kind,True)
        elif kind=='workspace' or kind in ('workspace:references','workspace:submission','workspace:delivery','workspace:approvals','workspace:history'):
            view=kind.split(':')[-1] if ':' in kind else 'overview'
            QDesktopServices.openUrl(QUrl(self.host.url+'/#view='+view+'&project='+self.host.session.project))
    @Slot(str,int,int,int)
    def observe(self,pid,notes,files,references):
        if self.kind!='chat' or pid!=self.host.session.project:return
        prior=self.host.session.observed.get(pid,(0,0,0));self.host.session.observed[pid]=(notes,files,references)
        for kind,count,old in [('notes',notes,prior[0]),('versions',files,prior[1]),('references',references,prior[2])]:
            if count>old and not self.host.session.windows.get(kind,{}).get('user_hidden',False):self.host.open_panel(kind,False)

class LocalPage(QWebEnginePage):
    def __init__(self,profile,host,kind,parent):
        super().__init__(profile,parent);self.host=host;self.allowed=host.url+'/?widget='+kind
        self.newWindowRequested.connect(lambda request:self.external(request.requestedUrl()))
    def external(self,url):
        text=url.toString()
        if url.scheme()=='https' or text.startswith(self.host.url+'/'):QDesktopServices.openUrl(url)
    def acceptNavigationRequest(self,url,nav_type,main):
        if not main:return False
        text=url.toString()
        if text==self.allowed or text=='about:blank':return True
        if text.startswith(self.host.url+'/download/') and re.fullmatch('[a-f0-9]{32}',url.path().split('/')[-1]):return True
        if nav_type==QWebEnginePage.NavigationType.NavigationTypeLinkClicked:self.external(url)
        return False
    def javaScriptConsoleMessage(self,level,message,line,source):
        if level==QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:print(f'Widget error {line}: {message}',file=sys.stderr,flush=True)

class DragTitle(QLabel):
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.window().windowHandle():self.window().windowHandle().startSystemMove()

class Edge(QWidget):
    def __init__(self,parent,edges,cursor):super().__init__(parent);self.edges=edges;self.setCursor(cursor)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.window().windowHandle():self.window().windowHandle().startSystemResize(self.edges)

class CompanionWindow(QWidget):
    def __init__(self,host,kind):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.host=host;self.kind=kind;self.folded=False;self.pinned=False;self.restoring=True;self.normal_height=560
        self.setObjectName('companion');self.setMinimumSize(300,220)
        self.setStyleSheet('QWidget#companion{background:#fbfcf8;border:1px solid #cdd8c8;border-radius:10px;} QLabel{color:#284534;} QPushButton{background:#edf2e8;color:#284534;border:0;border-radius:5px;padding:5px 7px;} QPushButton:hover{background:#dae6d5;}')
        layout=QVBoxLayout(self);layout.setContentsMargins(6,6,6,4);layout.setSpacing(4)
        bar=QHBoxLayout();self.title=DragTitle();self.title.setMinimumWidth(75);bar.addWidget(self.title,1)
        self.pin=QPushButton();self.pin.setCheckable(True);self.pin.clicked.connect(self.toggle_pin);bar.addWidget(self.pin)
        self.fold=QPushButton();self.fold.clicked.connect(self.toggle_fold);bar.addWidget(self.fold)
        self.hide_button=QPushButton('×');self.hide_button.clicked.connect(self.close);bar.addWidget(self.hide_button);layout.addLayout(bar)
        self.view=QWebEngineView(self);self.page=LocalPage(host.profile,host,kind,self.view);self.view.setPage(self.page)
        self.bridge=Bridge(host,kind,self);self.channel=QWebChannel(self.page);self.channel.registerObject('bridge',self.bridge);self.page.setWebChannel(self.channel)
        script=QWebEngineScript();script.setName('ArtFlow native channel');script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation);script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld);script.setRunsOnSubFrames(False)
        script.setSourceCode(host.channel_script+"\nnew QWebChannel(qt.webChannelTransport,function(c){window.artflowNative=c.objects.bridge;window.dispatchEvent(new Event('artflow-native-ready'));});")
        self.page.scripts().insert(script);layout.addWidget(self.view,1)
        self.grip=QSizeGrip(self);layout.addWidget(self.grip,0,Qt.AlignmentFlag.AlignRight)
        self.edges=[]
        for edges,cursor in [(Qt.Edge.LeftEdge,Qt.CursorShape.SizeHorCursor),(Qt.Edge.RightEdge,Qt.CursorShape.SizeHorCursor),(Qt.Edge.TopEdge,Qt.CursorShape.SizeVerCursor),(Qt.Edge.BottomEdge,Qt.CursorShape.SizeVerCursor)]:self.edges.append(Edge(self,edges,cursor))
        self.page.renderProcessTerminated.connect(self.crashed)
        self.restore();self.restoring=False;self.relabel();self.view.load(QUrl(self.page.allowed))
    def crashed(self,*args):
        self.bridge.release();self.host.tray.showMessage('ArtFlow','A component stopped. Reopen it from the ArtFlow menu to reload.');self.needs_reload=True
    def relabel(self):
        zh=self.host.session.language=='zh';name=NAMES[self.kind][int(zh)];self.title.setText(name);self.setWindowTitle('ArtFlow · '+name)
        self.pin.setText(('已置顶' if self.pinned else '置顶') if zh else ('Pinned' if self.pinned else 'Pin'))
        self.fold.setText(('展开' if self.folded else '收起') if zh else ('Expand' if self.folded else 'Fold'))
        self.hide_button.setToolTip('隐藏组件，保留记录' if zh else 'Hide component; keep records')
    def screens(self):return [(r.x(),r.y(),r.width(),r.height()) for r in (s.availableGeometry() for s in QApplication.screens())]
    def restore(self):
        base=QApplication.primaryScreen().availableGeometry();i=KINDS.index(self.kind)
        default=[base.x()+40+i*330,base.y()+50+i*20,440 if i==0 else (460 if self.kind=='references' else 340),660 if i==0 else (600 if self.kind=='references' else 440)]
        prefs=self.host.session.windows.get(self.kind,{})
        rect=visible_geometry(prefs.get('geometry',default),self.screens(),(300,220));self.setGeometry(*rect);self.normal_height=rect[3]
        if prefs.get('pinned'):self.toggle_pin(True)
        if prefs.get('folded'):self.toggle_fold()
    def remember(self):
        if self.restoring or self.host.exiting or not self.host.started:return
        previous=self.host.session.windows.get(self.kind,{})
        self.host.session.windows[self.kind]={**previous,'geometry':[self.x(),self.y(),self.width(),self.normal_height if self.folded else self.height()],'folded':self.folded,'pinned':self.pinned,'hidden':not self.isVisible()}
        self.host.schedule_save()
    def toggle_pin(self,checked):
        self.pinned=bool(checked);self.pin.setChecked(self.pinned);visible=self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,self.pinned)
        if visible:self.show_without_focus()
        self.relabel();self.remember()
    def toggle_fold(self):
        if not self.folded:self.normal_height=self.height();self.folded=True;self.view.hide();self.grip.hide();self.setMinimumHeight(42);self.setMaximumHeight(42);self.resize(self.width(),42)
        else:self.folded=False;self.setMaximumHeight(16777215);self.setMinimumHeight(220);self.resize(self.width(),self.normal_height);self.view.show();self.grip.show()
        self.relabel();self.remember()
    def show_without_focus(self):
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True);self.show();self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,False)
    def closeEvent(self,event):
        if self.host.exiting:event.accept();return
        event.ignore();self.hide();self.host.session.windows.setdefault(self.kind,{})['user_hidden']=True;self.remember()
    def moveEvent(self,event):super().moveEvent(event);self.remember()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'edges'):
            rects=[(0,5,5,max(0,self.height()-10)),(self.width()-5,5,5,max(0,self.height()-10)),(5,0,max(0,self.width()-10),5),(5,self.height()-5,max(0,self.width()-10),5)]
            for edge,rect in zip(self.edges,rects):edge.setGeometry(*rect);edge.setVisible(not self.folded);edge.raise_()
        self.remember()

class DesktopHost(QObject):
    def __init__(self,url,layout_file,backend=None):
        super().__init__();self.url=url;self.backend=backend;self.session=DesktopState(layout_file);self.windows={};self.exiting=False;self.started=False
        self.profile=QWebEngineProfile(self);self.profile.downloadRequested.connect(self.download)
        self.save_timer=QTimer(self);self.save_timer.setSingleShot(True);self.save_timer.timeout.connect(self.session.save)
        resource=QFile(':/qtwebchannel/qwebchannel.js')
        if not resource.open(QIODevice.OpenModeFlag.ReadOnly):raise RuntimeError('Qt WebChannel resource unavailable')
        self.channel_script=bytes(resource.readAll()).decode();resource.close()
        pixmap=QPixmap(32,32);pixmap.fill(QColor('#365f49'));painter=QPainter(pixmap);painter.setPen(QColor('white'));painter.drawText(pixmap.rect(),Qt.AlignmentFlag.AlignCenter,'A');painter.end();self.icon=QIcon(pixmap)
        self.tray=QSystemTrayIcon(self.icon,self);self.tray.activated.connect(lambda reason:self.open_panel('chat',True) if reason==QSystemTrayIcon.ActivationReason.Trigger else None);self.menu=QMenu();self.tray.setContextMenu(self.menu)
        self.dock=QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint);self.dock.setWindowTitle('ArtFlow');self.dock.setStyleSheet('QWidget{background:#edf2e8;color:#284534;} QPushButton{padding:7px;border:0;}');dock_layout=QHBoxLayout(self.dock);dock_layout.setContentsMargins(7,4,7,4)
        dock_layout.addWidget(DragTitle('ArtFlow'));self.dock_buttons={}
        for kind in KINDS:
            b=QPushButton();b.clicked.connect(lambda checked=False,k=kind:self.open_panel(k,True));dock_layout.addWidget(b);self.dock_buttons[kind]=b
        menu_button=QPushButton('⋯');menu_button.setMenu(self.menu);dock_layout.addWidget(menu_button)
        self.dock.adjustSize();self.relabel()
        for kind in KINDS:self.windows[kind]=CompanionWindow(self,kind);self.windows[kind].setWindowIcon(self.icon)
        self.tray.show()
        QApplication.instance().screenRemoved.connect(lambda screen:self.recover_positions())
        QApplication.instance().screenAdded.connect(self.watch_screen)
        for screen in QApplication.screens():self.watch_screen(screen)
    def watch_screen(self,screen):screen.availableGeometryChanged.connect(lambda rect:self.recover_positions())
    def recover_positions(self):
        if not self.started or self.exiting:return
        for window in self.windows.values():
            if window.isVisible():window.setGeometry(*visible_geometry([window.x(),window.y(),window.width(),window.height()],window.screens(),(300,42 if window.folded else 220)))
        rect=visible_geometry([self.dock.x(),self.dock.y(),self.dock.width(),self.dock.height()],self.windows['chat'].screens(),(250,34));self.dock.move(rect[0],rect[1])
    def schedule_save(self):self.save_timer.start(250)
    def broadcast(self):
        value=json.dumps(self.session.snapshot())
        for window in self.windows.values():window.bridge.changed.emit(value)
    def relabel(self):
        zh=self.session.language=='zh';self.menu.clear()
        for kind in KINDS:
            name=NAMES[kind][int(zh)];self.dock_buttons[kind].setText(name);self.menu.addAction(name,lambda k=kind:self.open_panel(k,True))
        self.menu.addSeparator();self.menu.addAction('恢复窗口位置' if zh else 'Reset window positions',self.reset_positions)
        self.menu.addAction('完整工作台' if zh else 'Full workspace',lambda:self.windows['chat'].bridge.openPanel('workspace'))
        self.menu.addAction('退出 ArtFlow' if zh else 'Quit ArtFlow',self.quit)
        for window in self.windows.values():window.relabel()
    def start(self):
        for kind,window in self.windows.items():
            prefs=self.session.windows.get(kind,{})
            if not prefs.get('hidden',kind!='chat'):window.show_without_focus()
        self.started=True
        for window in self.windows.values():window.remember()
        self.dock.adjustSize()
        available=QApplication.primaryScreen().availableGeometry();default=[available.x()+30,available.bottom()-65,self.dock.width(),self.dock.height()]
        rect=visible_geometry(self.session.windows.get('dock',{}).get('geometry',default),[(available.x(),available.y(),available.width(),available.height())],(250,40));self.dock.move(rect[0],rect[1]);self.dock.show()
        self.recover_positions()
    def open_panel(self,kind,activate=False):
        window=self.windows[kind]
        if activate:self.session.windows.setdefault(kind,{})['user_hidden']=False
        if getattr(window,'needs_reload',False):window.needs_reload=False;window.view.reload()
        window.setGeometry(*visible_geometry([window.x(),window.y(),window.width(),window.height()],window.screens(),(300,42 if window.folded else 220)))
        if activate:window.show();window.raise_();window.activateWindow()
        else:window.show_without_focus()
        window.remember()
    def reset_positions(self):
        for kind,window in self.windows.items():
            prefs=self.session.windows.get(kind,{});prefs.pop('geometry',None);window.restoring=True
            if window.folded:window.toggle_fold()
            window.restore();window.restoring=False;self.open_panel(kind,True)
    def download(self,item):
        if not re.fullmatch(re.escape(self.url)+r'/download/[a-f0-9]{32}',item.url().toString()):item.cancel();return
        zh=self.session.language=='zh'
        path,_=QFileDialog.getSaveFileName(self.windows['chat'],'保存交付包' if zh else 'Save delivery package',str(Path.home()/'Downloads'/'artflow-delivery.zip'),'ZIP (*.zip)')
        if not path:item.cancel();return
        destination=Path(path);item.setDownloadDirectory(str(destination.parent));item.setDownloadFileName(destination.name);item.accept()
    def quit(self):
        if self.session.owner:
            QMessageBox.information(self.windows['chat'],'ArtFlow','请等待当前操作结束后再退出。' if self.session.language=='zh' else 'Wait for the current operation to finish before quitting.');return
        for window in self.windows.values():window.remember()
        self.session.windows['dock']={'geometry':[self.dock.x(),self.dock.y(),self.dock.width(),self.dock.height()]}
        self.session.save();self.exiting=True;self.tray.hide()
        for window in self.windows.values():window.close();window.page.deleteLater()
        self.dock.close()
        if self.backend:self.backend.stop()
        QApplication.quit()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);parser.add_argument('--data-dir',default=str(ROOT/'data'));parser.add_argument('--layout-file');args=parser.parse_args()
    app=QApplication(sys.argv[:1]);app.setQuitOnLastWindowClosed(False);app.setApplicationName('ArtFlow');app.setFont(QFont('Microsoft YaHei UI',9))
    path=Path(args.layout_file) if args.layout_file else Path(args.data_dir)/'desktop-layout.json';path.parent.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(path)+'.lock')
    if not lock.tryLock(100):QMessageBox.information(None,'ArtFlow','ArtFlow desktop is already open. Use its tray icon.');return 1
    backend=Backend(args.port,args.data_dir)
    try:
        backend.start();host=DesktopHost(backend.url,path,backend);host.start();app.aboutToQuit.connect(backend.stop);return app.exec()
    except Exception as exc:backend.stop();QMessageBox.critical(None,'ArtFlow',str(exc));return 1
    finally:lock.unlock()

if __name__=='__main__':raise SystemExit(main())
