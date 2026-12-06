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
pl("U1", "RF_Module", "ESP32-S3-WROOM-1", 90, 33.5, rot=90, pads=esp, value="ESP32-S3-WROOM-1-N16R8")
pl("C1", *C0805, 62, 27, rot=0, pads={"1": "+3V3", "2": "GND"}, value="10uF")
pl("C2", *C0603, 56, 29, pads={"1": "+3V3", "2": "GND"}, value="100nF")
pl("R1", *R0603, 118, 27, pads={"1": "+3V3", "2": "EN"}, value="10k")
pl("C3", *C0603, 124, 29, pads={"1": "EN", "2": "GND"}, value="1uF")
pl("SW1", "Button_Switch_SMD", "SW_Push_1P1T_XKB_TS-1187A", 135, 33, pads={"1": "EN", "2": "GND"}, value="RESET")
pl("SW2", "Button_Switch_SMD", "SW_Push_1P1T_XKB_TS-1187A", 45, 33, pads={"1": "BOOT", "2": "GND"}, value="BOOT")
# LDO 5V→3V3
pl("U8", "Package_TO_SOT_SMD", "SOT-223-3_TabPin2", 20, 33, rot=90, pads={"1": "GND", "2": "+3V3", "3": "+5V"}, value="AMS1117-3.3")
pl("C8", *C0805, 30, 27, rot=30, pads={"1": "+5V", "2": "GND"}, value="10uF")

# 两路 DRV8871：左右
for ref, a, in1, in2, oa, ob, rl in (("U2", 195, "X_IN1", "X_IN2", "XA", "XB", "R2"), ("U3", 345, "Y_IN1", "Y_IN2", "YA", "YB", "R3")):
    pl(ref, "Package_SO", "HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm_ThermalVias", a, 29, rot=90,
       pads={"1": "GND", "2": in2, "3": in1, "4": "ILIM_" + ref, "5": "+12V", "6": oa, "7": "GND", "8": ob, "9": "GND"}, value="DRV8871DDAR")
    pl(rl, *R0603, a + 11, 27, pads={"1": "ILIM_" + ref, "2": "GND"}, value="33k")
    pl("C" + ref[1:] + "1", *C1206, a - 11, 28, rot=90, pads={"1": "+12V", "2": "GND"}, value="10uF/25V")
    pl("C" + ref[1:] + "2", *C0603, a, 37, rot=a + 90, pads={"1": "+12V", "2": "GND"}, value="100nF")

# 12V 输入（正上方边缘）+ 降压
pl("J1", "Connector_BarrelJack", "BarrelJack_CUI_PJ-063AH_Horizontal", 270, 34, rot=270, pads={"1": "VIN", "2": "GND"}, value="DC 12V")
pl("D1", "Diode_SMD", "D_SMA", 244, 32, rot=-26, pads={"1": "+12V", "2": "VIN"}, value="SS54")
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
pl("R6", *R0603, 168, 30, rot=90, pads={"1": "CC1", "2": "GND"}, value="5.1k")
pl("R7", *R0603, 160, 30, rot=90, pads={"1": "CC2", "2": "GND"}, value="5.1k")
pl("D2", "Diode_SMD", "D_SMA", 150, 32, rot=60, pads={"1": "+5V", "2": "VBUS"}, value="SS14")

# 灯环接口 + 无线供电开关（右边缘）
pl("J3", "Connector_JST", "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical", 8, 37, rot=90, pads={"1": "+5V", "2": "LED_DIN", "3": "GND"}, value="LED RING")
pl("R8", *R0603, 8, 29, rot=90, pads={"1": "LED_IO", "2": "LED_DIN"}, value="330R")
pl("J4", "Connector_JST", "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", 0, 37.5, rot=90, pads={"1": "+12V", "2": "WPT_SW"}, value="WPT TX")
pl("Q1", "Package_TO_SOT_SMD", "SOT-23", 358, 29, pads={"1": "WPT_G", "2": "GND", "3": "WPT_SW"}, value="AO3400")
pl("R9", *R0603, 2, 25, rot=90, pads={"1": "WPT_EN", "2": "WPT_G"}, value="100R")
pl("R10", *R0603, 352, 25, rot=90, pads={"1": "WPT_G", "2": "GND"}, value="10k")

