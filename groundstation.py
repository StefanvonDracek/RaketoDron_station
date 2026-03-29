import sys
import serial
from collections import deque
from PyQt6 import QtWidgets, QtCore
from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import QPointF
import pyqtgraph as pg
import pyqtgraph.opengl as gl
import csv
import time

PORT = "COM3"
BAUD = 115200
BUFFER = 500

header = [
    "logTime","autoMode","motorArmed","rcFailsafe",
    "Ch1","Ch2","Ch3","Ch4",
    "roll","pitch","yaw",
    "roll_output","pitch_output","yaw_output",
    "altitudeFused","verticalSpeed",
    "magHdg","yawErrMag",
    "outSX1","outSX2","outSY1","outSY2"
]

index = {n:i for i,n in enumerate(header)}
data = {n: deque(maxlen=BUFFER) for n in header}

colors = [
    (255, 0, 0),
    (0, 255, 0),
    (0, 0, 255),
    (255, 255, 0),
    (255, 0, 255),
    (0, 255, 255),
    (255, 165, 0),
    (128, 0, 128),
]

logfile = open(f"log_{int(time.time())}.csv","w",newline="")
logwriter = csv.writer(logfile)
logwriter.writerow(header)

ser = serial.Serial(PORT, BAUD, timeout=1)

# ================= HORIZON =================
class HorizonWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.roll = 0
        self.pitch = 0

    def set_attitude(self, r, p):
        self.roll = r
        self.pitch = p
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w,h = self.width(), self.height()
        size = min(w,h)-10
        cx,cy = w//2,h//2

        p.setPen(QPen(QColor(255,255,255),2))
        p.drawEllipse(cx-size//2,cy-size//2,size,size)

        path = QPainterPath()
        path.addEllipse(cx-size//2, cy-size//2, size, size)
        p.setClipPath(path)

        p.translate(cx,cy)

        scale = size/50
        p.translate(0, self.pitch * scale)

        p.rotate(-self.roll)

        p.setBrush(QColor(80,140,200))
        p.drawRect(-size,-size,size*2,size)

        p.setBrush(QColor(180,100,50))
        p.drawRect(-size,0,size*2,size)

        p.setPen(QPen(QColor(255,0,0),3))
        p.drawLine(QPointF(-size,0),QPointF(size,0))

        p.resetTransform()

# ================= COMPASS =================
class CompassWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.yaw=0

    def set_yaw(self,y):
        self.yaw=y
        self.update()

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w,h=self.width(),self.height()
        size=min(w,h)-10
        cx,cy=w//2,h//2

        p.translate(cx,cy)
        p.rotate(-self.yaw)

        p.setPen(QPen(QColor(255,255,255),2))
        p.drawEllipse(-size//2,-size//2,size,size)

        for _ in range(12):
            p.drawLine(QPointF(0,-size//2+10),QPointF(0,-size//2+20))
            p.rotate(30)

        p.resetTransform()
        p.drawText(cx-5,cy-size//2-5,"N")

# ================= MAIN =================
class GroundStation(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()

        self.resize(1800,900)

        central=QtWidgets.QWidget()
        self.setCentralWidget(central)

        main=QtWidgets.QHBoxLayout(central)

        # LEFT
        left=QtWidgets.QVBoxLayout()
        main.addLayout(left,11)

        self.plot=pg.PlotWidget()
        self.plot.addLegend()
        left.addWidget(self.plot)

        self.selector=QtWidgets.QTableWidget()
        self.selector.setColumnCount(11)
        self.selector.setRowCount(len(header)//11+1)

        for i,name in enumerate(header):
            r=i//11
            c=i%11
            item=QtWidgets.QTableWidgetItem(name)
            item.setCheckState(QtCore.Qt.CheckState.Unchecked)
            self.selector.setItem(r,c,item)

        left.addWidget(self.selector)

        self.compass=CompassWidget()
        self.compass.setMinimumHeight(200)
        left.addWidget(self.compass)

        # RIGHT
        right=QtWidgets.QVBoxLayout()
        main.addLayout(right,1)

        self.view3d=gl.GLViewWidget()
        right.addWidget(self.view3d)
        self.rocket=self.create_rocket()

        self.horizon=HorizonWidget()
        self.horizon.setMinimumHeight(300)
        right.addWidget(self.horizon)

        self.timer=QtCore.QTimer()
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(20)

    def create_rocket(self):
        md=gl.MeshData.cylinder(rows=10,cols=20,radius=[0.3,0.3],length=2)
        mesh=gl.GLMeshItem(meshdata=md,color=(1,0,0,1))
        self.view3d.addItem(mesh)
        return mesh

    def read_serial(self):
        try:
            line = ser.readline().decode(errors="ignore").strip()
        except:
            return

        if not line:
            return

        print("RAW:", line)

        parts = line.split(",")

        if parts[-1] == "":
            parts = parts[:-1]

        if len(parts) != len(header):
            print("BAD LENGTH:", len(parts))
            return

        for n in header:
            try:
                val = float(parts[index[n]])
                data[n].append(val)
            except:
                data[n].append(0)

    def update_graph(self): 
        self.plot.clear()

        color_index = 0

        for i in range(self.selector.rowCount()):
            for j in range(self.selector.columnCount()):

                item = self.selector.item(i,j)

                if item and item.checkState() == QtCore.Qt.CheckState.Checked:
                    name = item.text()

                    if len(data[name]):
                        vals = list(data[name])

                        color = colors[color_index % len(colors)]
                        color_index += 1

                        print("PLOT:", name, "last:", vals[-1])

                        self.plot.plot(
                            vals,
                            pen=pg.mkPen(color=color, width=2),
                            name=name
                        )

    def update_loop(self):
        for _ in range(1):
            self.read_serial()

        self.update_graph()

        if len(data["yaw"]):
            yaw = data["yaw"][-1]
            self.compass.set_yaw(yaw)

        if len(data["roll"]):
            r = data["roll"][-1]
            p = data["pitch"][-1]
            y = data["yaw"][-1]

            self.rocket.resetTransform()
            self.rocket.rotate(r,1,0,0)
            self.rocket.rotate(p,0,1,0)
            self.rocket.rotate(y,0,0,1)

            self.horizon.set_attitude(r,p)

# ================= RUN =================
if __name__=="__main__":
    app=QtWidgets.QApplication(sys.argv)
    w=GroundStation()
    w.show()
    sys.exit(app.exec())
    
    
    
    
    
    
    
    
# cd "C:\Users\KiLLer\Dropbox\raketodron\Notes_raketodron" 
# # python groundstation.py