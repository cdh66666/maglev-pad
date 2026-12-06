# 悬浮透明小电视 整机模型（真实尺寸，单位 mm → Blender 米 ×0.001）
# 用法: blender -b -P build.py -- <mode>   mode: hero | front | cut | explode | anim | export
import bpy, bmesh, math, os, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "hero"
OUT = os.path.join(HERE, "out"); os.makedirs(OUT, exist_ok=True)
M = 0.001

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------------- 尺寸（mm） ----------------
BASE_R, BASE_H, WALL, TOP_T = 50, 28, 2.5, 2.0
LID_T = 2.0
PCB_R, PCB_Z, PCB_T = 40, 6.0, 1.6
RING_RO, RING_RI, RING_H = 35, 20, 10          # 铁氧体环 Φ70×Φ40×10
COIL_R, COIL_H, COIL_POS = 7.5, 10, 11         # 线圈 Φ15×10，中心距 11
TX_R = 14                                      # 发射线圈 Φ28
GAP = 20                                       # 悬浮间隙
FLOAT_Z = BASE_H + GAP                         # 悬浮托盘底面
TRAY_R, TRAY_H = 23, 11
MAG_RO, MAG_RI, MAG_H = 20, 10, 5              # N52 Φ40×Φ20×5
CUBE = 25.4
SCREEN = 31.5

# ---------------- 工具 ----------------
def mat(name, color, rough=0.5, metal=0.0, trans=0.0, ior=1.45, emit=None, estr=0.0, coat=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Transmission Weight"].default_value = trans
    b.inputs["IOR"].default_value = ior
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Alpha"].default_value = alpha
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = estr
    return m

def cyl(name, r, h, z0=0, x=0, y=0, verts=128, m=None, rot=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * M, depth=h * M,
                                        location=(x * M, y * M, (z0 + h / 2) * M))
    o = bpy.context.object; o.name = name
    if rot: o.rotation_euler = rot
    if m: o.data.materials.append(m)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    return o

def box(name, sx, sy, sz, x=0, y=0, z0=0, m=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x * M, y * M, (z0 + sz / 2) * M))
    o = bpy.context.object; o.name = name; o.scale = (sx * M, sy * M, sz * M)
    bpy.ops.object.transform_apply(scale=True)
    if m: o.data.materials.append(m)
    return o

def cut(target, tool, apply=True):
    md = target.modifiers.new("cut", "BOOLEAN"); md.object = tool; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    if apply:
        bpy.context.view_layer.objects.active = target
        bpy.ops.object.modifier_apply(modifier=md.name)
        bpy.data.objects.remove(tool, do_unlink=True)

def bevel(o, w, seg=4):
    md = o.modifiers.new("bev", "BEVEL"); md.width = w * M; md.segments = seg; md.limit_method = "ANGLE"
    md.angle_limit = math.radians(40); md.harden_normals = False
    return md

def ring(name, ro, ri, h, z0, m, verts=128):
    o = cyl(name, ro, h, z0, m=m, verts=verts)
    cut(o, cyl(name + "_h", ri, h + 2, z0 - 1, verts=verts))
    return o

# ---------------- 材质 ----------------
SHELL = mat("壳体 雾面深空灰", (0.045, 0.05, 0.058), rough=0.42, coat=0.25)
FLOOR = mat("台面", (0.012, 0.013, 0.016), rough=0.18)
COPPER = mat("铜线圈", (0.95, 0.5, 0.3), rough=0.28, metal=1)
FERRITE = mat("铁氧体", (0.06, 0.06, 0.065), rough=0.8)
NICKEL = mat("钕磁铁镀镍", (0.8, 0.8, 0.82), rough=0.18, metal=1)
PCB = mat("阻焊绿", (0.01, 0.16, 0.08), rough=0.3, coat=0.5)
CHIP = mat("芯片黑", (0.02, 0.02, 0.022), rough=0.5)
SILVER = mat("屏蔽罩", (0.75, 0.75, 0.77), rough=0.3, metal=1)
GLASS = mat("棱镜玻璃", (1, 1, 1), rough=0.0, trans=1.0, ior=1.52)
SPLIT = mat("分光面", (0.9, 0.95, 1), rough=0.02, metal=1, alpha=0.08)
LED = mat("灯环", (0.6, 0.9, 1), rough=0.4, emit=(0.25, 0.75, 1.0), estr=3)
SCREEN_M = mat("屏幕", (0.01, 0.01, 0.012), rough=0.1, emit=(0.2, 0.6, 1.0), estr=2)

def holo_mat():
    m = bpy.data.materials.new("全息画面"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    if MODE == "anim":
        img = bpy.data.images.load(os.path.join(HERE, "holo_seq", "h001.png")); img.source = "SEQUENCE"
        tex.image = img; tex.image_user.frame_duration = 48; tex.image_user.use_auto_refresh = True; tex.image_user.use_cyclic = True
    else:
        tex.image = bpy.data.images.load(os.path.join(HERE, "holo.png"))
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 7
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], o.inputs["Surface"])
    return m
HOLO = holo_mat()

parts = {}   # name -> (obj, explode_dz)

# ================= 底座 =================
shell = cyl("底座外壳", BASE_R, BASE_H, 0, m=SHELL, verts=192)
cut(shell, cyl("_in", BASE_R - WALL, BASE_H - TOP_T + 1, -1, verts=192))
# 顶面灯环槽 + 悬浮定位浅圈
cut(shell, ring("_ledg", 43.5, 41.5, 2, BASE_H - 1.2, None, verts=192))
cut(shell, cyl("_mark", 24, 1, BASE_H - 0.4, verts=192))
# 背面 DC 插座孔 + USB-C 口
tool = cyl("_dc2", 4.2, 10, 0, verts=48); tool.rotation_euler = (math.radians(90), 0, 0); tool.location = (12 * M, (BASE_R - 1) * M, 12 * M)
cut(shell, tool)
usb = box("_usb", 9.6, 10, 3.6, x=-12, y=BASE_R - 1, z0=10.2); cut(shell, usb)
# 3 个螺丝柱（M3 自攻）
for a in (90, 210, 330):
    x, y = 44 * math.cos(math.radians(a)), 44 * math.sin(math.radians(a))
    boss = cyl("_boss", 3.2, BASE_H - TOP_T - LID_T, LID_T, x=x, y=y, verts=48)
    u = shell.modifiers.new("u", "BOOLEAN"); u.object = boss; u.operation = "UNION"; u.solver = "EXACT"
    bpy.context.view_layer.objects.active = shell; bpy.ops.object.modifier_apply(modifier="u")
    bpy.data.objects.remove(boss, do_unlink=True)
    cut(shell, cyl("_bh", 1.25, BASE_H - TOP_T - 1, LID_T - 0.5, x=x, y=y, verts=32))
bevel(shell, 2.2)
parts["底座外壳"] = (shell, 60)

led = ring("灯环导光圈", 43.4, 41.6, 1.6, BASE_H - 1.6, LED, verts=192); parts["灯环"] = (led, 60)

lid = cyl("底盖", BASE_R - WALL - 0.2, LID_T, 0, m=SHELL, verts=192)
for a in (90, 210, 330):
    x, y = 44 * math.cos(math.radians(a)), 44 * math.sin(math.radians(a))
    cut(lid, cyl("_lh", 1.7, 4, -1, x=x, y=y, verts=32))
    cut(lid, cyl("_lc", 3.0, 1.2, -0.01, x=x, y=y, verts=32))
parts["底盖"] = (lid, -12)

# PCB Φ80 + 器件
pcb = cyl("底座板", PCB_R, PCB_T, PCB_Z, m=PCB, verts=128)
for a in (90, 210, 330):
    x, y = 44 * math.cos(math.radians(a)), 44 * math.sin(math.radians(a))
    cut(pcb, cyl("_pn", 3.6, 4, PCB_Z - 1, x=x, y=y, verts=32))
parts["底座板"] = (pcb, 0)
comps = []
z_top = PCB_Z + PCB_T
# 背面：ESP32-S3 模组、2×DRV8871、降压、DC 座、USB-C
comps += [box("ESP32-S3", 18, 25.5, 3.1, x=-18, y=-14, z0=PCB_Z - 3.1, m=SILVER)]
comps += [box("DRV8871_A", 5, 6, 1.0, x=14, y=-22, z0=PCB_Z - 1, m=CHIP), box("DRV8871_B", 5, 6, 1.0, x=22, y=-14, z0=PCB_Z - 1, m=CHIP)]
comps += [box("降压", 6, 6, 1.0, x=20, y=6, z0=PCB_Z - 1, m=CHIP), box("电感", 7, 7, 3.5, x=24, y=16, z0=PCB_Z - 3.5, m=CHIP)]
comps += [box("DC座", 9, 14, 11, x=12, y=BASE_R - 10, z0=PCB_Z - 11 + 6, m=CHIP)]
comps += [box("USB-C", 9, 7.4, 3.2, x=-12, y=BASE_R - 7, z0=PCB_Z - 3.2 + 4.8, m=SILVER)]
for i, (x, y) in enumerate([(-4, -30), (4, -30), (30, -4), (-30, 6), (-28, 16), (28, -20)]):
    comps += [cyl(f"电容{i}", 2.5 if i < 2 else 1.6, 5 if i < 2 else 2, PCB_Z - (5 if i < 2 else 2), x=x, y=y, m=SILVER, verts=32)]
# 正面：霍尔 ×2
comps += [box("霍尔X", 4, 3, 1.5, x=0, y=0, z0=z_top, m=CHIP), box("霍尔Y", 3, 4, 1.5, x=4.5, y=4.5, z0=z_top, m=CHIP)]
for c in comps: parts[c.name] = (c, 0)

ferr = ring("铁氧体环", RING_RO, RING_RI, RING_H, z_top, FERRITE, verts=160); parts["铁氧体环"] = (ferr, 22)
for i, (dx, dy) in enumerate([(1, 0), (-1, 0), (0, 1), (0, -1)]):
    c = ring(f"线圈{i}", COIL_R, 2.6, COIL_H, z_top, COPPER, verts=64)
    c.location.x += dx * COIL_POS * M; c.location.y += dy * COIL_POS * M
    bob = ring(f"线圈骨架{i}", COIL_R + 0.6, 2.2, 0.8, z_top + COIL_H, CHIP, verts=64)
    bob.location.x += dx * COIL_POS * M; bob.location.y += dy * COIL_POS * M
    parts[c.name] = (c, 22); parts[bob.name] = (bob, 22)
tx = ring("发射线圈", TX_R, 6, 1.2, BASE_H - TOP_T - 1.4, COPPER, verts=96); parts["发射线圈"] = (tx, 42)
txf = cyl("发射铁氧体片", TX_R + 1, 0.6, BASE_H - TOP_T - 2.0, m=FERRITE, verts=96); parts["发射铁氧体片"] = (txf, 42)

# ================= 悬浮小电视 =================
fz = FLOAT_Z
tray = cyl("悬浮托盘", TRAY_R, TRAY_H, fz, m=SHELL, verts=160)
cut(tray, cyl("_mp", MAG_RO + 0.2, MAG_H + 0.01, fz - 0.01, verts=128))          # 底部磁铁槽
cut(tray, cyl("_inner", 19.5, TRAY_H - MAG_H - 3.5, fz + MAG_H + 1.0, verts=128))  # 线圈+电路板腔
cut(tray, box("_sq", CUBE + 0.4, CUBE + 0.4, 3.2, z0=fz + TRAY_H - 3))           # 棱镜方槽
bevel(tray, 1.2)
parts["悬浮托盘"] = (tray, 40)
mag = ring("N52 悬浮磁铁", MAG_RO, MAG_RI, MAG_H, fz, NICKEL); parts["N52 悬浮磁铁"] = (mag, 25)
rx = ring("接收线圈", 17, 6, 1.0, fz + MAG_H + 1.0, COPPER, verts=96); parts["接收线圈"] = (rx, 30)
fpcb = cyl("小电视板", 19, 1.0, fz + MAG_H + 2.2, m=PCB, verts=96); parts["小电视板"] = (fpcb, 34)
c3 = box("ESP32-C3", 6, 6, 0.9, x=-8, y=-6, z0=fz + MAG_H + 3.2, m=CHIP); parts["ESP32-C3"] = (c3, 34)
ant = box("天线", 7, 2, 0.6, x=-8, y=13, z0=fz + MAG_H + 3.2, m=CHIP); parts["天线"] = (ant, 34)
# 屏幕（1.54" 模组，嵌在方槽底）
scr_z = fz + TRAY_H - 3
scr = box("1.54寸彩屏", CUBE + 0.2, CUBE + 0.2, 1.4, z0=scr_z - 1.4 + 0.01, m=CHIP); parts["1.54寸彩屏"] = (scr, 48)
act = box("屏幕显示区", 23.4, 23.4, 0.05, z0=scr_z + 0.0, m=SCREEN_M); parts["屏幕显示区"] = (act, 48)
# 棱镜 + 分光面 + 全息像
cz = scr_z + 0.05
cube = box("分光棱镜", CUBE, CUBE, CUBE, z0=cz, m=GLASS)
bevel(cube, 0.25, 2); parts["分光棱镜"] = (cube, 60)
bpy.ops.mesh.primitive_plane_add(size=CUBE * math.sqrt(2) * M * 0.99, location=(0, 0, (cz + CUBE / 2) * M))
sp = bpy.context.object; sp.name = "分光面"; sp.scale = (CUBE / (CUBE * math.sqrt(2)) * 0.99, 1, 1)
sp.scale = (0.7, 0.7 * math.sqrt(2) / math.sqrt(2), 1); sp.rotation_euler = (math.radians(45), 0, 0)
sp.scale = (CUBE * 0.98 / (CUBE * math.sqrt(2) * 0.99), 1, 1); sp.data.materials.append(SPLIT)
parts["分光面"] = (sp, 60)
bpy.ops.mesh.primitive_plane_add(size=CUBE * 0.92 * M, location=(0, 0.6 * M, (cz + CUBE / 2) * M))
holo = bpy.context.object; holo.name = "全息像"; holo.rotation_euler = (math.radians(90), 0, 0); holo.data.materials.append(HOLO)
parts["全息像"] = (holo, 60)
holo.visible_shadow = False; holo.visible_diffuse = False; holo.visible_glossy = True

FLOAT_OBJS = ["悬浮托盘", "N52 悬浮磁铁", "接收线圈", "小电视板", "ESP32-C3", "天线", "1.54寸彩屏", "屏幕显示区", "分光棱镜", "分光面", "全息像"]

# ================= 导出 STL =================
if MODE == "export":
    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    for name, fn in [("底座外壳", "base_shell.stl"), ("底盖", "base_lid.stl"), ("悬浮托盘", "float_tray.stl"), ("灯环导光圈", "led_diffuser_ring.stl")]:
        bpy.ops.object.select_all(action="DESELECT"); o = bpy.data.objects[name]; o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.wm.stl_export(filepath=os.path.join(HERE, "stl", fn), export_selected_objects=True, global_scale=1000, apply_modifiers=True, ascii_format=False)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "maglev_tv.blend"))
    print("EXPORTED"); sys.exit(0)

# ================= 场景 =================
bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, 0)); floor = bpy.context.object; floor.data.materials.append(FLOOR)
for c in comps: pass
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.005, 0.008, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1

def area(name, loc, size, power, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc); l = bpy.context.object; l.name = name
    l.data.size = size; l.data.energy = power; l.data.color = color
    d = Vector((0, 0, 0.04)) - Vector(loc); l.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return l
area("主光", (-0.25, -0.2, 0.3), 0.25, 7)
area("轮廓光", (0.25, 0.25, 0.22), 0.12, 9, (0.6, 0.8, 1.0))
area("顶光", (0, 0, 0.45), 0.3, 2.5)
area("补光", (0.3, -0.25, 0.08), 0.2, 1.2, (1.0, 0.85, 0.7))

if MODE == "explode":
    for name, (o, dz) in parts.items():
        o.location.z += dz * 1.6 * M
    fo = {"N52 悬浮磁铁": 0, "接收线圈": 12, "小电视板": 22, "ESP32-C3": 22, "天线": 22, "悬浮托盘": 36,
          "1.54寸彩屏": 52, "屏幕显示区": 52, "分光棱镜": 70, "分光面": 70, "全息像": 70}
    for n, dz in fo.items():
        o = bpy.data.objects[n]; o.location.z += (dz + 100 - parts[n][1] * 1.6) * M

if MODE == "cut":
    for n in ("底座外壳", "底盖", "灯环导光圈", "悬浮托盘"):
        o = bpy.data.objects[n]
        t = box("_q" + n, 120, 120, 160, x=60, y=-60, z0=-10)
        t.hide_render = True
        md = o.modifiers.new("q", "BOOLEAN"); md.object = t; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    bpy.data.objects["铁氧体环"].modifiers.new("q", "BOOLEAN").object = bpy.data.objects["_q底座外壳"]
    bpy.data.objects["N52 悬浮磁铁"].modifiers.new("q", "BOOLEAN").object = bpy.data.objects["_q悬浮托盘"]

# 旋转：悬浮部分绕 Z 轴（动画）
if MODE == "anim":
    piv = bpy.data.objects.new("float_pivot", None); sc.collection.objects.link(piv)
    for n in FLOAT_OBJS:
        o = bpy.data.objects[n]; o.parent = piv
    sc.frame_start, sc.frame_end = 1, 96
    piv.rotation_euler = (0, 0, 0); piv.keyframe_insert("rotation_euler", frame=1)
    piv.rotation_euler = (0, 0, math.radians(-360)); piv.keyframe_insert("rotation_euler", frame=97)
    for fc in piv.animation_data.action.layers[0].strips[0].channelbag(piv.animation_data.action.slots[0]).fcurves if hasattr(piv.animation_data.action, "layers") else piv.animation_data.action.fcurves:
        for k in fc.keyframe_points: k.interpolation = "LINEAR"
    # 上下轻微浮动
    piv.location.z = 0; piv.keyframe_insert("location", index=2, frame=1)
    piv.location.z = 1.2 * M; piv.keyframe_insert("location", index=2, frame=49)
    piv.location.z = 0; piv.keyframe_insert("location", index=2, frame=97)

# 相机
cam_cfg = {
    "hero": ((0.24, -0.33, 0.16), (0, 0, 0.042), 70),
    "front": ((0.0, -0.36, 0.07), (0, 0, 0.05), 75),
    "cut": ((0.25, -0.30, 0.20), (0, 0, 0.035), 70),
    "explode": ((0.58, -0.78, 0.34), (0, 0, 0.125), 70),
    "anim": ((0.15, -0.36, 0.12), (0, 0, 0.045), 70),
}[MODE]
bpy.ops.object.camera_add(location=cam_cfg[0]); cam = bpy.context.object; sc.camera = cam
cam.data.lens = cam_cfg[2]; cam.data.clip_start = 0.005
cam.rotation_euler = (Vector(cam_cfg[1]) - Vector(cam_cfg[0])).to_track_quat("-Z", "Y").to_euler()
cam.data.dof.use_dof = MODE in ("hero", "front"); cam.data.dof.focus_distance = (Vector(cam_cfg[1]) - Vector(cam_cfg[0])).length
cam.data.dof.aperture_fstop = 5.6

# 渲染设置
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for t in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = t; prefs.get_devices()
        if any(d.type == t for d in prefs.devices): break
    except Exception: pass
for d in prefs.devices: d.use = True
sc.cycles.device = "GPU"
sc.cycles.samples = 48 if MODE == "anim" else 256
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 12; sc.cycles.transmission_bounces = 12; sc.cycles.transparent_max_bounces = 16
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
r = sc.render
if MODE == "anim":
    r.resolution_x, r.resolution_y = 720, 720
    r.filepath = os.path.join(OUT, "anim", "f####")
    r.image_settings.file_format = "PNG"
    bpy.ops.render.render(animation=True)
else:
    r.resolution_x, r.resolution_y = (1600, 1100) if MODE != "front" else (1200, 1200)
    r.filepath = os.path.join(OUT, MODE + ".png")
    bpy.ops.render.render(write_still=True)
print("DONE", MODE)
