"""PhotoPair — local, two-image comparison workbench."""
import tkinter as tk
import sys
from io import BytesIO
from tkinter import filedialog, messagebox
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps, ImageTk, ImageDraw, ImageFont

W,H=900,1080
INK='#122f39'
TEAL='#006e68'

def read_photo(path):
    with Image.open(path, formats=['JPEG','PNG','WEBP']) as im:
        if im.width*im.height>50000000:
            raise ValueError('Максимум 50 мегапикселей')
        im=ImageOps.exif_transpose(im).convert('RGBA')
        im.thumbnail((W,H),Image.Resampling.LANCZOS)
        out=Image.new('RGB',(W,H),INK)
        out.paste(im,((W-im.width)//2,(H-im.height)//2),im)
        return out

def matrix(src,dst):
    a,b=np.array(src,float)
    c,d=np.array(dst,float)
    if min(np.linalg.norm(a-b),np.linalg.norm(c-d))<35:
        raise ValueError('Поставьте точки дальше друг от друга.')
    z=complex(*(d-c))/complex(*(b-a))
    if not .5<=abs(z)<=2 or z.real<=0:
        raise ValueError('Проверьте масштаб и порядок точек.')
    m=np.array([[z.real,-z.imag],[z.imag,z.real]])
    return np.column_stack((m,c-m@a))

def auto(a,b):
    orb=cv.ORB_create(nfeatures=3500)
    def features(im):
        gray=cv.cvtColor(np.asarray(im),cv.COLOR_RGB2GRAY)
        return orb.detectAndCompute(gray,None)
    p,x=features(b)
    q,y=features(a)
    fail='Надёжного совпадения нет. Используйте режим «Точки».'
    if x is None or y is None:
        raise ValueError(fail)
    good=[r[0] for r in cv.BFMatcher(cv.NORM_HAMMING).knnMatch(x,y,k=2)
          if len(r)==2 and r[0].distance<.73*r[1].distance]
    if len(good)<10:
        raise ValueError(fail)
    u=np.float32([p[r.queryIdx].pt for r in good])
    v=np.float32([q[r.trainIdx].pt for r in good])
    m,mask=cv.estimateAffinePartial2D(u,v,ransacReprojThreshold=4)
    if m is None or mask.sum()<10 or mask.mean()<.45 or m[0,0]<.55 or not .6<=np.linalg.norm(m[:,0])<=1.65:
        raise ValueError(fail)
    if np.linalg.norm(np.ptp(u[mask.ravel()>0],axis=0))<120:
        raise ValueError(fail)
    return m

def render(im,m,boxes):
    out=im.copy()
    if m is not None:
        out=Image.fromarray(cv.warpAffine(np.asarray(im),m,(W,H),borderValue=(18,47,57)))
    for box in boxes:
        ImageDraw.Draw(out).rectangle(box,fill='#101215')
    return out

def collage(pair,vertical=False,brand=False):
    dx,dy=(0,H+84) if vertical else (W+12,0)
    out=Image.new('RGB',(W+dx,H+72+dy),'#ffffff')
    draw=ImageDraw.Draw(out)
    try:
        font=ImageFont.truetype('arial.ttf',32)
    except OSError:
        font=ImageFont.load_default(size=30)
    for i,im in enumerate(pair):
        x,y=i*dx,i*dy
        out.paste(im,(x,y+72))
        draw.text((x+24,y+15),['01   /   BEFORE','02   /   AFTER'][i],font=font,fill=TEAL)
        if brand:
            draw.text((x+595,y+15),'ProfMuradov.com',font=font,fill=INK)
    return out

def verified_png(im):
    stream=BytesIO()
    clean=Image.frombytes('RGB',im.size,im.convert('RGB').tobytes())
    clean.save(stream,'PNG')
    data=stream.getvalue()
    with Image.open(BytesIO(data)) as check:
        if check.info or check.mode!='RGB' or check.size!=clean.size or check.tobytes()!=clean.tobytes():
            raise ValueError('Проверка PNG не пройдена. Файл не сохранён.')
    return data

def save_new(path,im):
    data=verified_png(im)
    with open(path,'xb') as f:
        f.write(data)

class App:
    def __init__(self,root):
        self.root=root
        root.title('PhotoPair 0.2   /   ProfMuradov.com')
        root.geometry('1100x760')
        root.minsize(820,580)
        root.configure(bg='#eff4f3')
        def bar(bg='#eff4f3'):
            f=tk.Frame(root,bg=bg)
            f.pack(fill='x')
            return f
        def button(f,title,fn,color='white'):
            tk.Button(f,text=title,command=fn,bg=color,fg=INK if color=='white' else 'white',
                      font=('Segoe UI',10,'bold'),relief='flat',padx=10,pady=6,cursor='hand2').pack(side='left',padx=3,pady=6)
        top=bar(INK)
        tk.Label(top,text='  PhotoPair    /    ProfMuradov.com     ',bg=INK,fg='white',font=('Segoe UI',15,'bold')).pack(side='left')
        button(top,'1   Открыть «До»',lambda:self.load(0),TEAL)
        button(top,'2   Открыть «После»',lambda:self.load(1),TEAL)
        button(top,'Очистить всё',self.clear)
        button(top,'Демо',self.demo)
        f=bar()
        button(f,'Автовыравнивание',self.align,TEAL)
        button(f,'Точки',self.landmarks)
        button(f,'Сбросить наклон и масштаб',lambda:self.transform(None))
        button(f,'Маска',self.mask)
        button(f,'Найти и закрыть лица',self.faces)
        button(f,'Убрать маску',self.undo)
        self.note=tk.StringVar()
        tk.Label(bar(),textvariable=self.note,font=('Segoe UI',10),bg='#eff4f3',fg=INK,pady=5).pack()
        bottom=bar()
        bottom.pack_configure(side='bottom')
        self.vert=tk.BooleanVar()
        self.brand=tk.BooleanVar()
        for label,var in [('Вертикально',self.vert),('ProfMuradov.com',self.brand)]:
            tk.Checkbutton(bottom,text=label,variable=var,bg='#eff4f3',font=('Segoe UI',10)).pack(side='left')
        button(bottom,'Просмотр',self.preview)
        button(bottom,'Сохранить PNG',self.save,TEAL)
        tk.Label(bottom,text='Без отправки на сервер',fg=TEAL,bg='#eff4f3').pack(side='right',padx=12)
        self.canvas=tk.Canvas(root,bg='#dfe9e8',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True,padx=12)
        self.canvas.bind('<Configure>',self.draw)
        self.canvas.bind('<Button-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>',self.release)
        self.clear()

    def demo(self):
        if any(self.photos) and not messagebox.askyesno('Демо','Заменить текущую пару и маски тестовыми кадрами?'):return
        folder=Path(sys.executable if getattr(sys,'frozen',False) else __file__).parent
        try:pair=[read_photo(folder/name) for name in ['demo-before.png','demo-after.png']]
        except Exception:return messagebox.showerror('Демо','Поместите оба демонстрационных PNG рядом с программой.')
        self.photos=pair
        self.reset()
        self.note.set('Нажмите «Автовыравнивание», затем закройте слово DEMO на обоих кадрах.')

    def clear(self):
        self.photos=[None,None]
        self.reset()
        self.note.set('Выберите два снимка одного ракурса. Для первого запуска используйте тестовые изображения.')

    def reset(self):
        self.m=None
        self.boxes=[]
        self.points=[[],[]]
        self.start=None
        self.mask()

    def load(self,i):
        path=filedialog.askopenfilename(filetypes=[('Фото','*.jpg *.jpeg *.png *.webp')])
        if not path:return
        if self.boxes and not messagebox.askyesno('Замена','Сбросить все маски и выравнивание?'):return
        try:self.photos[i]=read_photo(path)
        except Exception as e:return messagebox.showerror('Не удалось открыть',str(e))
        self.reset()
        self.note.set('Проверьте пару. Выровняйте фото, затем закройте опознавательные детали.')

    def pair(self):
        return [render(im,self.m if i else None,[b for j,b in self.boxes if j==i]) if im else None
                for i,im in enumerate(self.photos)]

    def draw(self,event=None):
        c=self.canvas
        c.delete('all')
        self.refs=[]
        width,height=c.winfo_width(),c.winfo_height()
        self.s=max(.001,min((width-32)/(2*W),(height-50)/H))
        self.origins=[]
        for i,im in enumerate(self.pair()):
            x,y=width*(.25+.5*i)-W*self.s/2,38
            self.origins.append((x,y))
            c.create_text(x,18,anchor='w',text=['01    /    ДО','02    /    ПОСЛЕ'][i],font=('Segoe UI',11,'bold'),fill=TEAL)
            if im:
                ref=ImageTk.PhotoImage(im.resize((max(1,int(W*self.s)),max(1,int(H*self.s))),Image.Resampling.LANCZOS))
                self.refs.append(ref)
                c.create_image(x,y,anchor='nw',image=ref)
            else:
                c.create_rectangle(x,y,x+W*self.s,y+H*self.s,fill='white',outline='')
                c.create_text(x+W*self.s/2,y+H*self.s/2,text='+   Выбрать фото',fill=TEAL,font=('Segoe UI',14))
            for j,(u,v) in enumerate(self.points[i]):
                a,b=x+u*self.s,y+v*self.s
                c.create_oval(a-10,b-10,a+10,b+10,fill='#ffd566')
                c.create_text(a,b,text=str(j+1))

    def ready(self):
        if all(self.photos):return True
        self.note.set('Сначала откройте оба снимка.')
        return False

    def mask(self):
        self.mode='mask'
        self.points=[[],[]]
        self.note.set('Маска активна. Протяните мышью прямоугольник поверх детали, которую нужно скрыть.')
        self.draw()

    def transform(self,m):
        if self.boxes:
            self.note.set('Сначала уберите маски. Выравнивание может сместить скрытые области.')
            return
        self.m=m
        self.mask()
        self.note.set('Проверьте совпадение ориентиров. Теперь можно наносить маски.')

    def align(self):
        if not self.ready():return
        try:self.transform(auto(*self.photos))
        except (ValueError,cv.error) as e:self.note.set(str(e)[:95])

    def landmarks(self):
        if not self.ready():return
        self.transform(None)
        if self.boxes:return
        self.mode='points'
        self.note.set('Отметьте по две одинаковые неподвижные точки на каждом снимке в одном порядке.')

    def press(self,e):
        for i,(x,y) in enumerate(self.origins):
            u,v=int((e.x-x)/self.s),int((e.y-y)/self.s)
            if not (0<=u<W and 0<=v<H):continue
            if not self.photos[i]:return self.load(i)
            if self.mode=='points':
                if len(self.points[i])<2:self.points[i].append((u,v))
                self.draw()
                if all(len(p)==2 for p in self.points):
                    try:self.transform(matrix(self.points[1],self.points[0]))
                    except ValueError as err:
                        self.landmarks()
                        self.note.set(str(err)+' Повторите выбор.')
            else:self.start=(i,u,v,e.x,e.y)

    def drag(self,e):
        if self.start:
            self.canvas.delete('drag')
            self.canvas.create_rectangle(*self.start[3:],e.x,e.y,outline='#ffcb54',width=2,tags='drag')

    def release(self,e):
        if not self.start:return
        i,u,v,_,_=self.start
        self.start=None
        x,y=self.origins[i]
        a=max(0,min(W-1,int((e.x-x)/self.s)))
        b=max(0,min(H-1,int((e.y-y)/self.s)))
        if min(abs(a-u),abs(b-v))>3:
            self.boxes.append((i,(min(u,a),min(v,b),max(u,a),max(v,b))))
        self.draw()

    def undo(self):
        if self.boxes:self.boxes.pop()
        self.draw()

    def faces(self):
        if not self.ready():return
        detector=cv.CascadeClassifier(cv.data.haarcascades+'haarcascade_frontalface_default.xml')
        if detector.empty():
            self.note.set('Детектор недоступен. Используйте ручные маски.')
            return
        self.mask()
        n=len(self.boxes)
        for i,im in enumerate(self.pair()):
            gray=cv.cvtColor(np.asarray(im),cv.COLOR_RGB2GRAY)
            for x,y,w,h in detector.detectMultiScale(gray,1.1,5,minSize=(40,40)):
                self.boxes.append((i,(int(x-w*.15),int(y-h*.3),int(x+w*1.15),int(y+h*1.3))))
        self.draw()
        self.note.set(f'Добавлено масок: {len(self.boxes)-n}. Проверьте лица, татуировки, надписи и отражения вручную.')

    def output(self):
        return collage(self.pair(),self.vert.get(),self.brand.get())

    def preview(self,saving=False):
        if not self.ready():return
        original=self.output()
        im=original.copy()
        im.thumbnail((self.root.winfo_screenwidth()-120,self.root.winfo_screenheight()-235))
        window=tk.Toplevel(self.root)
        window.title('Проверьте все маски и границы кадра')
        window.ref=ImageTk.PhotoImage(im)
        tk.Label(window,image=window.ref).pack()
        if saving:
            counts=[sum(j==i for j,_ in self.boxes) for i in (0,1)]
            tk.Label(window,text=f'Маски до / после — {counts[0]} / {counts[1]}. Проверьте лица, надписи, отражения и татуировки.',
                     fg=TEAL if all(counts) else '#a0351c').pack()
            ok=tk.BooleanVar(window)
            accept=tk.Button(window,text='Выбрать место сохранения',state='disabled',bg=TEAL,fg='white',
                             command=lambda:self.write_file(window,original))
            tk.Checkbutton(window,variable=ok,text='Я проверил оба кадра и разрешение на использование. Маски не гарантируют анонимность.',
                           command=lambda:accept.configure(state='normal' if ok.get() else 'disabled')).pack()
            tk.Button(window,text='Вернуться к правке',command=window.destroy).pack(side='left',padx=8,pady=6)
            accept.pack(side='right',padx=8,pady=6)
        window.grab_set()

    def save(self):
        if not self.ready():return
        self.preview(True)

    def write_file(self,window,original):
        window.destroy()
        path=filedialog.asksaveasfilename(defaultextension='.png',initialfile='comparison.png',filetypes=[('PNG','*.png')])
        if not path:return
        if Path(path).suffix.lower()!='.png':return messagebox.showerror('Формат','Выберите имя с расширением .png')
        try:
            save_new(path,original)
        except FileExistsError:return messagebox.showerror('Файл существует','Выберите новое имя. Перезапись отключена.')
        except (OSError,ValueError) as e:return messagebox.showerror('Ошибка',str(e))
        self.note.set('PNG сохранён без исходных метаданных. Для следующей пары нажмите «Очистить всё».')

if __name__=='__main__':
    root=tk.Tk()
    App(root)
    root.mainloop()
