# 生成 MagLev Pad 控制板（Φ80 mm 圆板）—— 用 KiCad 自带 python 运行：
#   "%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe" build_board.py
# 步骤：放器件 + 连网络 → 导出 DSN 给 Freerouting 自动布线 → 导回 SES → 铺铜 → 保存 maglev_pad.kicad_pcb
import os, sys, math, subprocess
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
KI = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "KiCad", "10.0", "share", "kicad", "footprints")
OUT = os.path.join(HERE, "maglev_pad.kicad_pcb")
CX, CY, R = 100.0, 100.0, 46.5
mm = pcbnew.FromMM

board = pcbnew.BOARD()
board.SetCopperLayerCount(2)
ds = board.GetDesignSettings()
ds.SetCopperLayerCount(2)
ds.m_TrackMinWidth = mm(0.2)
ds.m_ViasMinSize = mm(0.6)
ds.m_MinThroughDrill = mm(0.2)

# 板框：Φ80 圆
circ = pcbnew.PCB_SHAPE(board)
circ.SetShape(pcbnew.SHAPE_T_CIRCLE)
circ.SetCenter(pcbnew.VECTOR2I(mm(CX), mm(CY)))
circ.SetEnd(pcbnew.VECTOR2I(mm(CX + R), mm(CY)))
circ.SetLayer(pcbnew.Edge_Cuts)
circ.SetWidth(mm(0.1))
board.Add(circ)
# 3 个 M3 安装孔
for ang in (135, 225, 315):
    a = math.radians(ang)
    fp = pcbnew.FootprintLoad(os.path.join(KI, "MountingHole.pretty"), "MountingHole_3.2mm_M3")
    fp.SetPosition(pcbnew.VECTOR2I(mm(CX + 41.5 * math.cos(a)), mm(CY + 41.5 * math.sin(a))))
    fp.SetReference(f"H{ang}")
    board.Add(fp)

nets = {}
def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]

def place(ref, lib, name, x, y, rot=0, bottom=False, pads=None, value=""):
    fp = pcbnew.FootprintLoad(os.path.join(KI, lib + ".pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint not found: {lib}:{name}")
    fp.SetReference(ref)
    fp.SetValue(value or name)
    fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    fp.SetOrientationDegrees(rot)
    board.Add(fp)
    if bottom:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    for p in fp.Pads():
        num = p.GetNumber()
        if pads and num in pads:
            p.SetNet(net(pads[num]))
    return fp

R0603 = ("Resistor_SMD", "R_0603_1608Metric")
C0603 = ("Capacitor_SMD", "C_0603_1608Metric")
C0805 = ("Capacitor_SMD", "C_0805_2012Metric")
C1206 = ("Capacitor_SMD", "C_1206_3216Metric")

# ---------------- 顶面：线圈 + 霍尔（悬浮区） ----------------
coil_r = 16
coils = {"L1": (coil_r, 0, "XA", "XM"), "L2": (-coil_r, 0, "XB", "XM"),   # X+ / X- 反向串联：XA→L1→XM→L2→XB
         "L3": (0, coil_r, "YA", "YM"), "L4": (0, -coil_r, "YB", "YM")}
for ref, (dx, dy, n1, n2) in coils.items():
    place(ref, "Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", CX + dx - 1.27 if dx == 0 else CX + dx,
          CY + dy if dx == 0 else CY + dy - 1.27, rot=90 if dx == 0 else 0, pads={"1": n1, "2": n2}, value="COIL")
for ref, dx, dy, out in (("U5", 6, 0, "HALL_X"), ("U6", 0, 6, "HALL_Y"), ("U7", 0, 0, "HALL_Z")):
    place(ref, "Package_TO_SOT_SMD", "SOT-23", CX + dx, CY + dy, pads={"1": "+3V3", "2": out, "3": "GND"}, value="DRV5055A1")
    place("C" + ref[1:] + "0", *C0603, CX + dx, CY + dy, bottom=True, pads={"1": "+3V3", "2": "GND"}, value="100nF")

# ---------------- 底面：控制电路（极坐标排布在线圈区外圈 r>=23） ----------------
B = True
def P(a, r):
    t = math.radians(a)
    return CX + r * math.cos(t), CY + r * math.sin(t)
def pl(ref, lib, name, a, r, rot=0, pads=None, value=""):
    x, y = P(a, r)
    return place(ref, lib, name, x, y, rot=rot, bottom=B, pads=pads, value=value)

# ESP32-S3-WROOM-1：最下方，横放（天线朝左下边缘）
esp = {"1": "GND", "2": "+3V3", "3": "EN", "4": "X_IN1", "5": "X_IN2", "6": "Y_IN1", "7": "Y_IN2", "12": "LED_IO",
       "13": "USB_DM", "14": "USB_DP", "15": "HALL_Z", "17": "WPT_EN", "27": "BOOT", "38": "HALL_Y", "39": "HALL_X",
       "40": "GND", "41": "GND", "42": "GND"}
pl("U1", "RF_Module", "ESP32-S3-WROOM-1", 90, 33, rot=0, pads=esp, value="ESP32-S3-WROOM-1-N16R8")
pl("C1", *C0805, 62, 27, rot=0, pads={"1": "+3V3", "2": "GND"}, value="10uF")
pl("C2", *C0603, 56, 29, pads={"1": "+3V3", "2": "GND"}, value="100nF")
pl("R1", *R0603, 118, 27, pads={"1": "+3V3", "2": "EN"}, value="10k")
pl("C3", *C0603, 124, 29, pads={"1": "EN", "2": "GND"}, value="1uF")
pl("SW1", "Button_Switch_SMD", "SW_Push_1P1T_XKB_TS-1187A", 128, 37, pads={"1": "EN", "2": "GND"}, value="RESET")
pl("SW2", "Button_Switch_SMD", "SW_Push_1P1T_XKB_TS-1187A", 52, 38, pads={"1": "BOOT", "2": "GND"}, value="BOOT")
# LDO 5V→3V3
pl("U8", "Package_TO_SOT_SMD", "SOT-223-3_TabPin2", 38, 32, rot=90, pads={"1": "GND", "2": "+3V3", "3": "+5V"}, value="AMS1117-3.3")
pl("C8", *C0805, 30, 25, rot=30, pads={"1": "+5V", "2": "GND"}, value="10uF")

# 两路 DRV8871：左右
for ref, a, in1, in2, oa, ob, rl in (("U2", 195, "X_IN1", "X_IN2", "XA", "XB", "R2"), ("U3", 345, "Y_IN1", "Y_IN2", "YA", "YB", "R3")):
    pl(ref, "Package_SO", "HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm", a, 29, rot=90,
       pads={"1": "GND", "2": in2, "3": in1, "4": "ILIM_" + ref, "5": "+12V", "6": oa, "7": "GND", "8": ob, "9": "GND"}, value="DRV8871DDAR")
    pl(rl, *R0603, a - 12 if ref == "U3" else a - 9, 26, pads={"1": "ILIM_" + ref, "2": "GND"}, value="33k")
    pl("C" + ref[1:] + "1", *C1206, a - 12 if ref == "U3" else a + 12, 36, rot=90, pads={"1": "+12V", "2": "GND"}, value="10uF/25V")
    pl("C" + ref[1:] + "2", *C0603, a, 37, rot=a + 90, pads={"1": "+12V", "2": "GND"}, value="100nF")

# 12V 输入（正上方边缘）+ 降压
pl("J1", "Connector_BarrelJack", "BarrelJack_CUI_PJ-063AH_Horizontal", 270, 34, rot=270, pads={"1": "VIN", "2": "GND"}, value="DC 12V")
pl("D1", "Diode_SMD", "D_SMA", 238, 26, rot=-32, pads={"1": "+12V", "2": "VIN"}, value="SS54")
pl("C4", "Capacitor_SMD", "CP_Elec_6.3x7.7", 224, 32, pads={"1": "+12V", "2": "GND"}, value="220uF/25V")
pl("U4", "Package_TO_SOT_SMD", "SOT-23-6", 296, 28, pads={"1": "GND", "2": "SW", "3": "+12V", "4": "FB", "5": "+12V", "6": "BST"}, value="TPS54202")
pl("C5", *C0603, 290, 33, pads={"1": "BST", "2": "SW"}, value="100nF")
pl("L5", "Inductor_SMD", "L_Bourns_SRN6045TA", 314, 33, pads={"1": "SW", "2": "+5V"}, value="15uH")
pl("C6", *C1206, 326, 28, rot=90, pads={"1": "+5V", "2": "GND"}, value="22uF")
pl("R4", *R0603, 302, 35, pads={"1": "+5V", "2": "FB"}, value="100k")
pl("R5", *R0603, 288, 27, pads={"1": "FB", "2": "GND"}, value="13.7k")
pl("C7", *C0805, 304, 24.5, pads={"1": "+12V", "2": "GND"}, value="10uF/25V")

# USB-C（左边缘）
usb = {"A4": "VBUS", "B4": "VBUS", "A9": "VBUS", "B9": "VBUS", "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND",
       "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "SH": "GND"}
pl("J2", "Connector_USB", "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", 180, 37.5, rot=90, pads=usb, value="USB-C")
pl("R6", *R0603, 170, 28.5, rot=90, pads={"1": "CC1", "2": "GND"}, value="5.1k")
pl("R7", *R0603, 161, 28.5, rot=90, pads={"1": "CC2", "2": "GND"}, value="5.1k")
pl("D2", "Diode_SMD", "D_SMA", 153, 35, rot=63, pads={"1": "+5V", "2": "VBUS"}, value="SS14")

# 灯环接口 + 无线供电开关（右边缘）
pl("J3", "Connector_JST", "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical", 24, 40, rot=114, pads={"1": "+5V", "2": "LED_DIN", "3": "GND"}, value="LED RING")
pl("R8", *R0603, 24, 31, rot=90, pads={"1": "LED_IO", "2": "LED_DIN"}, value="330R")
pl("J4", "Connector_JST", "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", 6, 41, rot=96, pads={"1": "+12V", "2": "WPT_SW"}, value="WPT TX")
pl("Q1", "Package_TO_SOT_SMD", "SOT-23", 8, 31, pads={"1": "WPT_G", "2": "GND", "3": "WPT_SW"}, value="AO3400")
pl("R9", *R0603, 15, 27, rot=90, pads={"1": "WPT_EN", "2": "WPT_G"}, value="100R")
pl("R10", *R0603, 1, 27, rot=90, pads={"1": "WPT_G", "2": "GND"}, value="10k")

# 丝印标题
txt = pcbnew.PCB_TEXT(board)
txt.SetText("MagLev Pad v1  动号科技")
txt.SetPosition(pcbnew.VECTOR2I(mm(CX), mm(CY - 26)))
txt.SetLayer(pcbnew.F_SilkS)
txt.SetTextSize(pcbnew.VECTOR2I(mm(1.6), mm(1.6)))
board.Add(txt)

# 网络类：电源线粗一点
ns = board.GetDesignSettings().m_NetSettings
board.BuildListOfNets()
pcbnew.SaveBoard(OUT, board)
if "--noroute" in sys.argv: sys.exit(0)

# ---- Freerouting 自动布线 ----
dsn = os.path.join(HERE, "maglev_pad.dsn"); ses = os.path.join(HERE, "maglev_pad.ses")
pcbnew.ExportSpecctraDSN(board, dsn)
jar = os.path.join(HERE, "tools", "freerouting.jar")
subprocess.run(["java", "-jar", jar, "-de", dsn, "-do", ses, "-mp", "12", "-mt", "1", "--gui.enabled=false"], check=False, timeout=900)
if os.path.exists(ses):
    pcbnew.ImportSpecctraSES(board, ses)
    print("routed")
else:
    print("no SES")

# ---- 两面 GND 铺铜 ----
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net("GND"))
    poly = z.Outline()
    poly.NewOutline()
    for i in range(72):
        a = 2 * math.pi * i / 72
        poly.Append(mm(CX + (R - 0.5) * math.cos(a)), mm(CY + (R - 0.5) * math.sin(a)))
    z.SetMinThickness(mm(0.25))
    board.Add(z)
filler = pcbnew.ZONE_FILLER(board)
filler.Fill(board.Zones())
pcbnew.SaveBoard(OUT, board)
print("saved", OUT)
