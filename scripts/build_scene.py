"""
艾欧尼亚 · 灵树神龛  —— 场景生成脚本 (Blender 5.3)
用法：在 Blender 的 Scripting 面板打开本文件，点 Run Script。
会清空当前场景，然后自动生成：地形、灵树、神龛、石灯笼、石头、
远景石柱、悬浮岛、瀑布、雾、天空、灯光和相机。
"""
import bpy, bmesh, math, random
from mathutils import Vector, noise, Matrix

random.seed(7)

# ---------------------------------------------------------------- 工具函数
def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                 bpy.data.lights, bpy.data.cameras, bpy.data.textures):
        for b in list(coll):
            if b.users == 0:
                coll.remove(b)

def get_coll(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c

def link(obj, coll):
    get_coll(coll).objects.link(obj)
    return obj

def mat(name, color, rough=0.8, emit=None, emit_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = emit_strength
    return m

def noise_mat(name, c1, c2, scale=3.0, rough=0.85, c3=None, moss=None):
    """两色(或三色)噪波混合材质：比纯色多一点手绘的斑驳感"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = rough
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 6
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.35, (*c1, 1)
    e[1].position, e[1].color = 0.65, (*c2, 1)
    if c3:
        n = e.new(0.9); n.color = (*c3, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    col_out = ramp.outputs["Color"]
    if moss:
        # 朝上的面长青苔：法线 Z 越大越绿
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.55
        mr.inputs["From Max"].default_value = 0.85
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = 'RGBA'
        mix.inputs["B"].default_value = (*moss, 1)
        nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
        nt.links.new(col_out, mix.inputs["A"])
        col_out = mix.outputs["Result"]
    nt.links.new(col_out, p.inputs["Base Color"])
    return m

def mesh_obj(name, bm, coll, material=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if smooth:
        for poly in me.polygons:
            poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    if material:
        ob.data.materials.append(material)
    return link(ob, coll)

def add_displace(ob, strength=0.5, size=1.0, kind='CLOUDS'):
    t = bpy.data.textures.new(ob.name + "_tex", kind)
    if kind == 'CLOUDS':
        t.noise_scale = size
    elif kind == 'VORONOI':
        t.noise_scale = size
    mod = ob.modifiers.new("Displace", 'DISPLACE')
    mod.texture = t
    mod.strength = strength
    mod.texture_coords = 'GLOBAL'
    return mod

# ---------------------------------------------------------------- 地形
def ground_h(x, y):
    """地面高度函数：山丘中心在灵树，往后(+Y)是悬崖边，下面是云海"""
    hill = 3.2 * math.exp(-((x + 3) ** 2 + (y - 6) ** 2) / 260.0)
    rolling = 0.9 * noise.noise(Vector((x * 0.06, y * 0.06, 0.3)))
    small = 0.25 * noise.noise(Vector((x * 0.3, y * 0.3, 1.7)))
    h = hill + rolling + small
    # 悬崖：Y>18 以后急剧下落（右侧更早下落，露出远景）
    edge = 18 - max(0.0, x - 4) * 0.35
    if y > edge:
        h -= (y - edge) ** 1.6 * 0.9
    return h

def build_ground(M):
    bm = bmesh.new()
    nx, ny = 160, 120
    x0, x1, y0, y1 = -45, 45, -30, 34
    verts = []
    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            y = y0 + (y1 - y0) * j / ny
            row.append(bm.verts.new((x, y, ground_h(x, y))))
        verts.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))
    return mesh_obj("Ground", bm, "Terrain", M["grass"])

# ---------------------------------------------------------------- 灵树
def build_tree(M, base=Vector((-3.0, 6.0, 0.0))):
    base.z = ground_h(base.x, base.y) - 0.3
    branches = []          # (点列表, 半径列表)
    tips = []

    def grow(p, d, length, radius, depth):
        pts, rads = [p.copy()], [radius]
        steps = 6
        cur, dirv = p.copy(), d.normalized()
        for k in range(1, steps + 1):
            # 弯曲：加一点噪波扰动 + 轻微下垂
            jitter = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.5, 0.6))) * 0.28
            dirv = (dirv + jitter).normalized()
            if depth >= 2:
                dirv.z -= 0.05
                dirv.normalize()
            cur = cur + dirv * (length / steps)
            pts.append(cur.copy())
            rads.append(radius * (1 - 0.55 * k / steps))
        branches.append((pts, rads))
        if depth >= 4 or radius < 0.08:
            tips.append(cur.copy())
            return
        n_child = 3 if depth < 2 else random.choice((2, 3))
        for c in range(n_child):
            ang = 2 * math.pi * c / n_child + random.uniform(-0.5, 0.5)
            spread = 1.0 + depth * 0.1
            nd = (dirv * (1.0 - spread * 0.5) +
                  Vector((math.cos(ang), math.sin(ang), 0)) * spread).normalized()
            if depth == 0:
                nd.z = max(nd.z, 0.22)   # 主枝斜着向外撑开
            grow(cur, nd, length * random.uniform(0.72, 0.9), rads[-1] * 0.82, depth + 1)

    grow(base, Vector((0.12, 0.04, 1)), 10.0, 2.7, 0)

    # 树根：沿地面蜿蜒铺开
    for r in range(9):
        ang = 2 * math.pi * r / 9 + random.uniform(-0.25, 0.25)
        L = random.uniform(5, 10)
        pts, rads = [], []
        for k in range(10):
            t = k / 9
            x = base.x + math.cos(ang) * L * t + random.uniform(-0.25, 0.25)
            y = base.y + math.sin(ang) * L * t + random.uniform(-0.25, 0.25)
            z = ground_h(x, y) + (2.4 * (1 - t) ** 2) - 0.1
            pts.append(Vector((x, y, z)))
            rads.append(1.15 * (1 - t) + 0.1)
        branches.append((pts, rads))

    cu = bpy.data.curves.new("TreeWood", 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 3
    cu.resolution_u = 4
    cu.use_fill_caps = True
    for pts, rads in branches:
        sp = cu.splines.new('NURBS')
        sp.points.add(len(pts) - 1)
        for i, (pt, rd) in enumerate(zip(pts, rads)):
            sp.points[i].co = (*pt, 1)
            sp.points[i].radius = rd
        sp.use_endpoint_u = True
        sp.order_u = 3
    wood = bpy.data.objects.new("TreeWood", cu)
    wood.data.materials.append(M["bark"])
    link(wood, "Tree")

    # 树冠：在枝梢长出一团团的叶簇（一个网格对象，方便管理）
    bm = bmesh.new()
    for tip in tips:
        if random.random() < 0.25:   # 留一些空隙，让树枝和天空透出来
            continue
        for _ in range(random.randint(3, 6)):
            r = random.uniform(0.7, 1.5)
            off = Vector((random.uniform(-2.2, 2.2), random.uniform(-2.2, 2.2), random.uniform(-0.8, 1.0)))
            mtx = Matrix.Translation(tip + off + Vector((0, 0, 1.0))) @ Matrix.Diagonal((r * 1.2, r * 1.2, r * 0.8, 1))
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0, matrix=mtx)
    canopy = mesh_obj("Canopy", bm, "Tree", M["leaves"])
    add_displace(canopy, strength=0.6, size=0.25)
    return base, tips

# ---------------------------------------------------------------- 神龛
def box(bm, center, size, rot_z=0.0):
    mtx = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, 'Z') @ Matrix.Diagonal((*size, 1))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mtx)

def build_shrine(M, pos=Vector((2.6, 1.8, 0)), rot=math.radians(-20)):
    pos.z = ground_h(pos.x, pos.y)
    R = Matrix.Rotation(rot, 4, 'Z')
    S = 1.5
    def P(x, y, z):
        return pos + (R @ Vector((x, y, z))) * S

    wood = bmesh.new()
    box(wood, P(0, 0, 0.35), (3.9, 3.3, 1.05), rot)                 # 台基
    box(wood, P(0, -0.2, 1.55), (3.0, 2.4, 2.55), rot)              # 墙体
    for sx in (-1.05, 1.05):                                       # 柱子
        for sy in (-1.05, 0.65):
            box(wood, P(sx, sy, 1.55), (0.24, 0.24, 2.85), rot)
    for k in range(3):                                             # 台阶
        box(wood, P(0, -1.3 - k * 0.3, 0.5 - k * 0.2), (1.65, 0.5, 0.3), rot)
    box(wood, P(0, -1.06, 2.35), (3.45, 0.18, 0.18), rot)           # 横梁
    mesh_obj("ShrineWood", wood, "Shrine", M["wood"], smooth=False)

    # 屋顶：两片向外翘起的坡面
    roof = bmesh.new()
    nx, ny = 12, 6
    for side in (-1, 1):
        grid = []
        for j in range(ny + 1):
            row = []
            for i in range(nx + 1):
                u = i / nx * 2 - 1           # -1..1 沿屋脊
                v = j / ny                   # 0 屋脊 → 1 檐口
                x = u * 1.85
                y = side * v * 1.75
                z = 3.25 - v * 1.05 + (v ** 3) * 0.35 + (abs(u) ** 4) * 0.35 * v  # 檐角上翘
                row.append(roof.verts.new(P(x, y - 0.2, z)))
            grid.append(row)
        for j in range(ny):
            for i in range(nx):
                f = [grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]]
                roof.faces.new(f if side > 0 else f[::-1])
    ro = mesh_obj("ShrineRoof", roof, "Shrine", M["roof"])
    sol = ro.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.18
    # 注连绳小纸垂（白色小片）
    pap = bmesh.new()
    for k in range(5):
        box(pap, P(-0.8 + k * 0.4, -1.12, 2.05), (0.12, 0.03, 0.45), rot)
    mesh_obj("ShrinePaper", pap, "Shrine", M["paper"], smooth=False)

# ---------------------------------------------------------------- 石灯笼
def build_lantern(M, x, y, scale=1.0, tilt=0.0, lit=False):
    z = ground_h(x, y) - 0.05
    bm = bmesh.new()
    def cyl(zc, r1, r2, h, segs=8):
        mtx = Matrix.Translation((0, 0, zc))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r1, radius2=r2, depth=h, matrix=mtx)
    cyl(0.15, 0.45, 0.4, 0.3, 6)       # 底座
    cyl(0.75, 0.14, 0.14, 0.9, 8)      # 柱身
    cyl(1.25, 0.38, 0.32, 0.15, 6)     # 中台
    box(bm, Vector((0, 0, 1.62)), (0.5, 0.5, 0.6))   # 火袋
    cyl(2.05, 0.62, 0.12, 0.35, 6)     # 笠
    cyl(2.35, 0.1, 0.0, 0.3, 8)        # 宝珠
    ob = mesh_obj("Lantern", bm, "Props", M["stone"], smooth=False)
    ob.location = (x, y, z)
    ob.scale = (scale,) * 3
    ob.rotation_euler = (tilt, tilt * 0.5, random.uniform(0, 1))
    bev = ob.modifiers.new("Bevel", 'BEVEL'); bev.width = 0.03; bev.segments = 2
    if lit:   # 灯笼里一点暖光：给暗处“说得通的光源”
        L = bpy.data.lights.new("LanternLight", 'POINT')
        L.energy = 25 * scale; L.color = (1.0, 0.6, 0.3); L.shadow_soft_size = 0.2
        lo = bpy.data.objects.new("LanternLight", L)
        lo.location = (x, y, z + 1.62 * scale)
        link(lo, "Lights")
    return ob

# ---------------------------------------------------------------- 石头
def build_rock(M, x, y, size, coll="Props", z=None, squash=0.55, mat_key="stone"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    ob = mesh_obj("Rock", bm, coll, M[mat_key])
    ob.location = (x, y, ground_h(x, y) if z is None else z)
    ob.scale = (size * random.uniform(0.9, 1.4), size * random.uniform(0.8, 1.2), size * squash)
    ob.rotation_euler.z = random.uniform(0, 6.28)
    add_displace(ob, strength=0.35, size=0.6)
    return ob

# ---------------------------------------------------------------- 远景：石柱 / 悬浮岛 / 瀑布
def build_pillar(M, x, y, height, radius, top=True, floating=False):
    bm = bmesh.new()
    if floating:
        # 倒锥形的悬浮岛
        mtx = Matrix.Translation((0, 0, -height * 0.5))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius * 0.15,
                              radius2=radius, depth=height, matrix=mtx)
    else:
        mtx = Matrix.Translation((0, 0, height * 0.5))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius * 1.15,
                              radius2=radius * 0.85, depth=height, matrix=mtx)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=6, use_grid_fill=True)
    ob = mesh_obj("Pillar", bm, "Background", M["cliff"])
    ob.location = (x, y, -25 if not floating else 0)
    if floating:
        ob.location.z = height + random.uniform(10, 25)
    add_displace(ob, strength=radius * 0.35, size=radius * 0.5)
    if top:   # 顶上一丛秋色植被
        bm2 = bmesh.new()
        for _ in range(6):
            r = radius * random.uniform(0.25, 0.45)
            off = Vector((random.uniform(-0.7, 0.7) * radius, random.uniform(-0.7, 0.7) * radius, 0))
            mtx = Matrix.Translation(off) @ Matrix.Diagonal((r, r, r * 0.6, 1))
            bmesh.ops.create_icosphere(bm2, subdivisions=2, radius=1.0, matrix=mtx)
        f = mesh_obj("PillarFoliage", bm2, "Background", M["autumn"])
        f.location = (x, y, ob.location.z + (height if not floating else 0.2))
        add_displace(f, strength=radius * 0.15, size=radius * 0.3)
    return ob

def build_waterfall(M, x, y, top, bottom, width):
    bm = bmesh.new()
    v = [bm.verts.new((x - width / 2, y, top)), bm.verts.new((x + width / 2, y, top)),
         bm.verts.new((x + width / 2 * 1.4, y + 0.5, bottom)), bm.verts.new((x - width / 2 * 1.4, y + 0.5, bottom))]
    bm.faces.new(v)
    return mesh_obj("Waterfall", bm, "Background", M["water"], smooth=False)

# ---------------------------------------------------------------- 天空 / 雾 / 光 / 相机
def build_world():
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    # 天空渐变：地平线暖金 → 中段粉 → 顶部灰紫
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (1.0, 0.72, 0.42, 1)
    e[1].position, e[1].color = 0.55, (0.36, 0.26, 0.42, 1)
    mid = e.new(0.18); mid.color = (0.95, 0.52, 0.5, 1)
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    # Generated 的 Z 对世界是 -1..1 的方向；用 Map Range 把 0..1 映射到渐变
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.6
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

def build_fog(M):
    # 云海：悬崖下方一大块体积雾
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 120, -14)) @ Matrix.Diagonal((400, 220, 26, 1)))
    link_ob = mesh_obj("CloudSea", bm, "Atmosphere", M["cloudsea"], smooth=False)
    # 全场薄雾：拉开前后景的空间层次
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 80, 20)) @ Matrix.Diagonal((400, 260, 80, 1)))
    mesh_obj("AirHaze", bm, "Atmosphere", M["haze"], smooth=False)

def build_lights_camera():
    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 4.0
    sun.color = (1.0, 0.78, 0.55)
    sun.angle = math.radians(3)
    so = bpy.data.objects.new("Sun", sun)
    # 夕阳在右后方，逆光打亮树冠边缘
    so.rotation_euler = (math.radians(72), 0, math.radians(150))
    link(so, "Lights")

    fill = bpy.data.lights.new("SkyFill", 'SUN')
    fill.energy = 0.6
    fill.color = (0.6, 0.55, 0.9)        # 冷紫色补光：阴影偏紫
    fo = bpy.data.objects.new("SkyFill", fill)
    fo.rotation_euler = (math.radians(50), 0, math.radians(-30))
    link(fo, "Lights")

    cam = bpy.data.cameras.new("Camera")
    cam.lens = 24
    co = bpy.data.objects.new("Camera", cam)
    co.location = (5.0, -30.0, 4.0)
    co.rotation_euler = (math.radians(89), 0, math.radians(9))
    link(co, "Lights")
    bpy.context.scene.camera = co

# ---------------------------------------------------------------- 材质库
def build_materials():
    return {
        "grass":   noise_mat("Grass", (0.62, 0.36, 0.10), (0.85, 0.55, 0.18), 1.5, c3=(0.55, 0.22, 0.08)),
        "bark":    noise_mat("Bark", (0.20, 0.12, 0.07), (0.36, 0.24, 0.14), 8.0, moss=(0.22, 0.32, 0.10)),
        "leaves":  noise_mat("Leaves", (0.42, 0.02, 0.18), (0.85, 0.12, 0.35), 2.5, rough=0.9, c3=(1.0, 0.45, 0.6)),
        "wood":    noise_mat("Wood", (0.22, 0.12, 0.06), (0.38, 0.22, 0.12), 6.0),
        "roof":    noise_mat("Roof", (0.25, 0.18, 0.12), (0.30, 0.36, 0.16), 4.0, moss=(0.28, 0.38, 0.12)),
        "paper":   mat("Paper", (0.95, 0.93, 0.88)),
        "blade":   noise_mat("Blade", (0.55, 0.30, 0.08), (0.95, 0.68, 0.25), 0.3, rough=0.7, c3=(0.70, 0.30, 0.10)),
        "petal":   mat("Petal", (1.0, 0.35, 0.55), 0.6, emit=(1.0, 0.4, 0.6), emit_strength=0.3),
        "spark":   mat("Spark", (1.0, 0.8, 1.0), 0.5, emit=(1.0, 0.75, 1.0), emit_strength=12.0),
        "stone":   noise_mat("Stone", (0.30, 0.30, 0.30), (0.50, 0.48, 0.45), 5.0, moss=(0.25, 0.35, 0.12)),
        "cliff":   noise_mat("Cliff", (0.30, 0.20, 0.20), (0.62, 0.42, 0.32), 0.4, c3=(0.80, 0.55, 0.38)),
        "autumn":  noise_mat("Autumn", (0.60, 0.25, 0.08), (0.85, 0.45, 0.15), 1.5),
        "water":   mat("Water", (0.9, 0.92, 1.0), 0.2, emit=(0.9, 0.92, 1.0), emit_strength=1.2),
        "cloudsea": volume_mat("CloudSea", (1.0, 0.85, 0.88), 0.06),
        "haze":    volume_mat("Haze", (1.0, 0.82, 0.78), 0.0005),
    }

def volume_mat(name, color, density):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1)
    v.inputs["Density"].default_value = density
    nt.links.new(v.outputs["Volume"], nt.nodes["Material Output"].inputs["Volume"])
    return m


# ---------------------------------------------------------------- 草 / 灌木 / 花瓣（补东西）
def _hidden(ob):
    ob.hide_render = True
    ob.hide_viewport = True
    ob.location = (0, 0, -200)

def build_grass(M):
    # 一丛草 = 9 片弯曲的细长三角形
    bm = bmesh.new()
    for k in range(9):
        ang = random.uniform(0, 6.28)
        h = random.uniform(0.5, 1.0)
        lean = random.uniform(0.15, 0.4)
        d = Vector((math.cos(ang), math.sin(ang), 0))
        side = Vector((-d.y, d.x, 0)) * 0.035
        root = d * random.uniform(0, 0.12)
        mid = root + d * lean * 0.4 + Vector((0, 0, h * 0.55))
        tip = root + d * lean + Vector((0, 0, h))
        v = [bm.verts.new(root - side), bm.verts.new(root + side),
             bm.verts.new(mid + side * 0.6), bm.verts.new(mid - side * 0.6), bm.verts.new(tip)]
        bm.faces.new(v[:4]); bm.faces.new((v[3], v[2], v[4]))
    tuft = mesh_obj("GrassTuft", bm, "Hidden", M["blade"], smooth=False)
    _hidden(tuft)
    ground = bpy.data.objects["Ground"]
    ps_mod = ground.modifiers.new("Grass", 'PARTICLE_SYSTEM')
    ps = ps_mod.particle_system.settings
    ps.type = 'HAIR'
    ps.count = 45000
    ps.hair_length = 1.0
    ps.render_type = 'OBJECT'
    ps.instance_object = tuft
    ps.particle_size = 1.0
    ps.size_random = 0.6
    ps.use_rotations = True
    ps.rotation_mode = 'GLOB_Z'
    ps.phase_factor_random = 2.0
    ps.use_advanced_hair = True
    ps.distribution = 'RAND'
    ground.particle_systems[0].seed = 3
    # 草不要长到悬崖下面：用顶点组控制密度（越低越稀）
    vg = ground.vertex_groups.new(name="grass_density")
    for v in ground.data.vertices:
        w = 1.0 if v.co.z > -1.0 else 0.0
        if v.co.y > 15: w *= 0.4
        vg.add([v.index], w, 'REPLACE')
    ground.particle_systems[0].vertex_group_density = "grass_density"

def build_bushes(M):
    # 秋色灌木：扎堆放在画面左右两侧和树根边
    spots = [(-13, -13, 1.6), (-11.5, -14.5, 1.0), (13, -12, 1.5), (14.5, -10, 1.0),
             (-9, 2, 1.2), (10, 4, 1.1), (-15, -2, 1.3), (16, -2, 1.2)]
    for (x, y, sz) in spots:
        bm = bmesh.new()
        for _ in range(5):
            r = sz * random.uniform(0.4, 0.7)
            off = Vector((random.uniform(-0.8, 0.8) * sz, random.uniform(-0.6, 0.6) * sz, r * 0.5))
            mtx = Matrix.Translation(off) @ Matrix.Diagonal((r, r, r * 0.8, 1))
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0, matrix=mtx)
        b = mesh_obj("Bush", bm, "Props", M["autumn"])
        b.location = (x, y, ground_h(x, y) - 0.1)
        add_displace(b, strength=0.35 * sz, size=0.35)

def build_petals(M):
    # 花瓣：小的粉色弯片，散布在树冠下到前景的空中
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=1, size=0.09)
    for v in bm.verts:
        v.co.z = (v.co.x ** 2) * 6
        v.co.y *= 0.6
    petal = mesh_obj("Petal", bm, "Hidden", M["petal"])
    _hidden(petal)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, -4, 6)) @ Matrix.Diagonal((34, 26, 10, 1)))
    em = mesh_obj("PetalEmitter", bm, "Hidden", None, smooth=False)
    em.display_type = 'WIRE'
    em.hide_render = True
    mod = em.modifiers.new("Petals", 'PARTICLE_SYSTEM')
    ps = mod.particle_system.settings
    ps.count = 700
    ps.frame_start = 1; ps.frame_end = 1; ps.lifetime = 10000
    ps.emit_from = 'VOLUME'
    ps.physics_type = 'NO'
    ps.render_type = 'OBJECT'
    ps.instance_object = petal
    ps.particle_size = 1.0
    ps.size_random = 0.5
    ps.use_rotations = True
    ps.rotation_mode = 'NONE'
    ps.rotation_factor_random = 1.0
    ps.show_unborn = True
    ps.use_dead = True

    # 树冠里的灵光点：发光的小球
    sp = bmesh.new()
    bmesh.ops.create_icosphere(sp, subdivisions=1, radius=0.08)
    spark = mesh_obj("Spark", sp, "Hidden", M["spark"])
    _hidden(spark)
    canopy = bpy.data.objects["Canopy"]
    mod = canopy.modifiers.new("Sparks", 'PARTICLE_SYSTEM')
    ps = mod.particle_system.settings
    ps.count = 400
    ps.frame_start = 1; ps.frame_end = 1; ps.lifetime = 10000
    ps.emit_from = 'FACE'
    ps.physics_type = 'NO'
    ps.render_type = 'OBJECT'
    ps.instance_object = spark
    ps.size_random = 0.7
    ps.show_unborn = True
    ps.use_dead = True

# ---------------------------------------------------------------- 主流程
def main():
    clear_scene()
    M = build_materials()
    build_world()
    build_ground(M)
    build_tree(M)
    build_shrine(M)

    # 石灯笼：前景两座大的(一座歪倒)，树下几座小的
    build_lantern(M, -6.0, -16.0, 1.3, tilt=0.12, lit=True)
    build_lantern(M, 6.5, -17.0, 1.4, tilt=-0.05)
    build_lantern(M, -1.0, -1.0, 0.9, lit=True)
    build_lantern(M, 6.8, 0.0, 0.85, lit=True)
    build_lantern(M, 6.0, 0.5, 0.7, tilt=0.35)

    # 散落的石头（扎堆，有疏有密）
    for (x, y, s) in [(-8.5, -17, 1.2), (-9.5, -15.5, 0.7), (-2.5, -12, 1.4), (-0.8, -13, 0.6),
                      (4.5, -14, 0.9), (9.5, -12, 1.1), (3, -6, 0.6), (-11, -8, 1.0), (1, 0, 0.5)]:
        build_rock(M, x, y, s)

    # 远景石柱（右侧为主，左侧大悬崖）
    build_pillar(M, 16, 48, 52, 6)
    build_pillar(M, 30, 60, 64, 9)
    build_pillar(M, 6, 70, 40, 5)
    build_pillar(M, -34, 50, 60, 14)
    build_pillar(M, -55, 80, 70, 16)
    build_pillar(M, 48, 85, 75, 12)
    # 悬浮岛
    build_pillar(M, 36, 75, 16, 7, floating=True)
    build_pillar(M, 22, 55, 6, 3, floating=True)
    build_pillar(M, 44, 95, 8, 4, floating=True)
    # 远山
    for (x, y, h, r) in [(-20, 160, 50, 40), (25, 170, 45, 45), (70, 150, 55, 35), (-70, 150, 45, 40)]:
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=2, depth=h,
                              matrix=Matrix.Translation((0, 0, h / 2)))
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=4, use_grid_fill=True)
        mo = mesh_obj("Mountain", bm, "Background", M["cliff"])
        mo.location = (x, y, -15)
        add_displace(mo, strength=8, size=10)

    # 瀑布
    build_waterfall(M, 27, 52, 34, -10, 2.5)
    build_waterfall(M, -24, 44, 28, -10, 3.0)
    build_waterfall(M, 44, 76, 40, -10, 2.0)

    build_fog(M)
    build_lights_camera()
    build_grass(M)
    build_bushes(M)
    build_petals(M)

def setup_render(engine='BLENDER_EEVEE', res=(1280, 720)):
    s = bpy.context.scene
    s.render.engine = engine
    s.render.resolution_x, s.render.resolution_y = res
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = 'AgX - Medium High Contrast'
    if engine == 'BLENDER_EEVEE':
        s.eevee.taa_render_samples = 32
        s.eevee.use_shadows = True
        s.eevee.volumetric_end = 250
        s.eevee.volumetric_tile_size = '4'

main()
setup_render()
