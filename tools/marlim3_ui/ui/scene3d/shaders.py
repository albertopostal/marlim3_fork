"""The shaders of the 3D scene (GLSL 3.30).

The meshes come from ``scenery``. What is inside the pipe is not a mesh: ``PIPE`` works it out at each pixel of a
ribbon that faces the eye, from the number of the pattern there and the holdup (``flow_scene.Stations``, in a
texture), as what a ray through the tube meets first. Lengths there are in radii of the pipe, and the position in
its section is (across the ribbon, towards the eye).
"""

from __future__ import annotations

from .scenery import LAYERS, RESERVOIR, SUN

_SUN = "const vec3 SUN = normalize(vec3({}, {}, {}));\n".format(*SUN)

NOISE = """
float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}
// layers of noise, each finer and fainter; those finer than a pixel (of size `px`, in cells) are left out
float layers(vec2 p, float px, int count) {
    float total = 0.0, weight = 0.5, all = 0.0;
    for (int k = 0; k < count; ++k) {
        total += weight * mix(noise(p), 0.5, smoothstep(0.4, 1.1, px));
        all += weight;
        weight *= 0.5; p = p * 2.03 + vec2(17.1, 9.2); px *= 2.03;
    }
    return total / all;
}
"""

MESH_VERTEX = """#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec4 aData;
uniform mat4 uView;
out vec3 vPos;
out vec3 vNormal;
out vec4 vData;
void main() {
    vPos = aPos; vNormal = aNormal; vData = aData;
    gl_Position = uView * vec4(aPos, 1.0);
}
"""

RIBBON_VERTEX = """#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aWay;
layout(location = 2) in vec4 aData;  // radius, along, side
uniform mat4 uView;
uniform vec3 uEye;
uniform float uPixel;   // size of a pixel at the distance of 1
uniform float uLeast;   // half the least width of the ribbon, in pixels
uniform float uSpread;  // width of the ribbon, in widths of the tube
out vec3 vPos;
out vec3 vWay;
out float vAlong;
out float vAcross;
out float vRadius;      // drawn
out float vPixel;       // radii in a pixel
void main() {
    vec3 toEye = uEye - aPos;
    float far = length(toEye);
    vec3 way = normalize(aWay), side = cross(toEye / far, way);
    side = normalize(side + vec3(1e-6, 2e-6, 0.0));
    float radius = max(aData.x, uLeast * uPixel * far);
    vAcross = aData.z * uSpread;
    vPos = aPos + side * vAcross * radius;
    vWay = way; vAlong = aData.y; vRadius = radius; vPixel = uPixel * far / radius;
    gl_Position = uView * vec4(vPos, 1.0);
}
"""

BACKDROP_VERTEX = """#version 330 core
out vec2 vAt;
void main() {
    vAt = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(vAt * 2.0 - 1.0, 0.9999, 1.0);
}
"""

BACKDROP = """#version 330 core
in vec2 vAt;
out vec4 fColor;
uniform vec3 uTop, uBottom;
void main() { fColor = vec4(mix(uBottom, uTop, smoothstep(0.0, 1.0, vAt.y)), 1.0); }
"""

LIGHT = "\n" + _SUN + """
uniform vec3 uFog;       // the deep water, which dims what is far in it
uniform vec3 uSea;       // surface (or -100 on land), back of the block, 0
vec3 lit(vec3 color, vec3 normal) {
    float d = dot(normal, SUN) * 0.5 + 0.5;
    return color * (0.34 + 0.78 * d * d);
}
vec3 fogged(vec3 color, vec3 pos) {
    if (pos.y > uSea.x) return color;
    return mix(color, uFog, 0.34 * smoothstep(0.25, 1.0, pos.z / uSea.y));
}
"""

SOLID = """#version 330 core
in vec3 vPos;
in vec3 vNormal;
in vec4 vData;
out vec4 fColor;
uniform vec3 uEye;
""" + LIGHT + """
void main() {
    vec3 normal = normalize(vNormal), eye = normalize(uEye - vPos);
    if (dot(normal, eye) < 0.0) normal = -normal;
    vec3 color = lit(vData.rgb, normal);
    color += vData.a * pow(max(dot(normal, normalize(SUN + eye)), 0.0), 28.0) * vec3(0.9);
    fColor = vec4(fogged(color, vPos), 1.0);
}
"""

GROUND = """#version 330 core
in vec3 vPos;
in vec3 vNormal;
in vec4 vData;  // along the outline, height of the bed, material, shadow
out vec4 fColor;
uniform vec3 uSand, uSandDark;
uniform vec3 uStrata[9];
uniform vec3 uSalt, uGrain;
uniform vec4 uBlock;  // left, right, height of the bottom of the well, bottom
""" + NOISE + LIGHT + f"""
const int RESERVOIR = {RESERVOIR};
const float DEPTH[{len(LAYERS)}] = float[{len(LAYERS)}]({", ".join(map(str, LAYERS))});
""" + """

vec3 rock(float u, float y, float bed, float px) {
    float tall = max(bed - uBlock.z, 1e-3), wide = uBlock.y - uBlock.x;
    // the fault: an inclined line, with the layers on its right lower
    float x = (u - uBlock.x) / wide;
    float fault = 0.585 + 0.16 * (y - bed + 0.12 * tall) / wide;
    float below = smoothstep(0.09, 0.13, (bed - y) / tall);
    float side = step(fault, x);
    float shift = -0.030 * side * below * tall / 0.55;
    // an arch under the middle of the block
    float arch = (0.115 * exp(-pow((x - 0.56) / 0.27, 2.0)) - 0.030) * tall;
    float depth = 0.0, edge = 1.0;
    int layer = 8;
    float before = bed;
    for (int k = 0; k < 8; ++k) {
        float wave = 0.016 * tall * (layers(vec2(u * 9.0 + 31.0 * float(k), float(k) * 7.7), px * 9.0, 4) - 0.5) * 2.0;
        float at = bed - DEPTH[k] * tall + (arch + shift) * smoothstep(0.04, 0.30, DEPTH[k]) + wave;
        if (y > at) { layer = k; edge = min(before - y, y - at); break; }
        before = at;
    }
    vec3 color = uStrata[layer];
    vec2 p = vec2(u, y - arch * 0.8 - shift);
    float grain = layers(p * vec2(62.0, 300.0), px * 300.0, 3) - 0.5;
    float fine = layers(p * vec2(420.0, 760.0), px * 700.0, 2) - 0.5;
    if (layer == 5) {
        color = mix(color, uSalt, smoothstep(0.36, 0.68, layers(p * vec2(9.0, 15.0), px * 15.0, 4)));
        color *= 1.0 + 0.10 * fine;
    } else if (layer == RESERVOIR) {
        float g = noise(p * 230.0) * 0.7 + noise(p * 470.0) * 0.3;
        float blur = clamp(px * 260.0, 0.0, 1.0);
        color = mix(uGrain, color, mix(smoothstep(0.40, 0.52, g), 0.56, smoothstep(0.55, 1.0, blur)));
    } else {
        color *= 1.0 + (layer == 8 ? 0.35 : 0.46) * grain + 0.26 * fine;
    }
    color *= 0.90 + 0.10 * smoothstep(0.0, 0.004, edge);
    // the trace of the fault, dashed
    float trace = abs(x - fault) * wide;
    float dash = step(0.42, fract(y * 62.0));
    color = mix(color, vec3(0.10, 0.09, 0.10), below * dash * (1.0 - smoothstep(0.0009, 0.0009 + px, trace)) * 0.85);
    return color * (0.97 - 0.16 * clamp((bed - y) / tall, 0.0, 1.0));
}

void main() {
    float px = max(length(fwidth(vPos)) * 0.7, 1e-6);
    vec3 color;
    if (vData.z > 0.5) {
        color = rock(vData.x, vPos.y, vData.y, px);
        color *= 0.80 + 0.20 * abs(vNormal.z);
    } else {
        vec2 p = vPos.xz;
        float patches = layers(p * 7.0 + 3.0, px * 7.0, 4);
        color = mix(uSandDark, uSand, smoothstep(0.28, 0.66, patches));
        color *= 1.0 + 0.34 * (layers(p * vec2(90.0, 150.0), px * 150.0, 3) - 0.5);
        float wet = smoothstep(0.5, 0.75, layers(p * vec2(4.0, 9.0) + 40.0, px * 9.0, 3));
        color = mix(color, color * vec3(0.80, 0.95, 1.02), 0.7 * wet);
        color = lit(color, normalize(vNormal)) * 1.04;
        color *= 1.0 - 0.42 * vData.w;
    }
    fColor = vec4(fogged(color, vPos), 1.0);
}
"""

WATER = """#version 330 core
in vec3 vPos;
in vec3 vNormal;
in vec4 vData;  // along the outline, height (or depth), material
out vec4 fColor;
uniform vec3 uEye;
uniform vec3 uTop, uMiddle, uDeep, uWaveLight, uWaveDark;
uniform vec3 uSpan;    // the lowest of the sea bed, the surface, back of the block
uniform float uClear;  // how much of a wall of water is seen (1: all of it)
""" + NOISE + """
void main() {
    if (vData.z > 0.5) {  // the surface
        vec2 p = vPos.xz * vec2(30.0, 44.0);
        float px = length(fwidth(p));
        float a = 1.0 - abs(2.0 * mix(noise(p + 2.0 * noise(p * 0.5)), 0.5, smoothstep(0.5, 1.6, px)) - 1.0);
        float b = 1.0 - abs(2.0 * mix(noise(p * 2.3 + 9.0), 0.5, smoothstep(0.3, 0.9, px)) - 1.0);
        float crest = pow(a * (0.55 + 0.45 * b), 2.2);
        bool under = uEye.y < vPos.y;
        vec3 color = mix(uWaveDark, uWaveLight, clamp(crest * 1.25 + 0.10, 0.0, 1.0));
        if (!under) color = mix(color, uTop, 0.35);
        float edge = smoothstep(0.0, 0.012, min(-vPos.z, 1.0));
        fColor = vec4(mix(uWaveLight, color, 0.4 + 0.6 * edge), under ? 0.90 : 0.62);
        return;
    }
    float h = clamp((vPos.y - uSpan.x) / max(uSpan.y - uSpan.x, 1e-4), 0.0, 1.0);
    vec3 color = mix(uDeep, uMiddle, smoothstep(0.05, 0.62, h));
    color = mix(color, uTop, 0.75 * smoothstep(0.50, 1.02, h));
    // shafts of light, leaning, from the surface down
    float tall = max(uSpan.y - uSpan.x, 1e-3), down = uSpan.y - vPos.y;
    float u = vData.x + 0.20 * down;
    float shaft = 0.6 * noise(vec2(u * 7.0, 1.0 + down * 0.9 / tall)) + 0.4 * noise(vec2(u * 19.0, 5.0 + down * 1.4 / tall));
    float light = smoothstep(0.42, 0.86, shaft) * pow(h, 1.15);
    color += light * vec3(0.17, 0.27, 0.29);
    color -= (1.0 - smoothstep(0.18, 0.46, shaft)) * h * vec3(0.05, 0.07, 0.06);
    if (abs(vNormal.x) > 0.5) color = mix(color, uTop, 0.10 + 0.10 * h);
    fColor = vec4(color, uClear);
}
"""

PARTICLE_VERTEX = """#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 2) in vec4 aData;  // size, brightness
uniform mat4 uView;
uniform float uDot;  // pixels
out float vBright;
void main() {
    gl_Position = uView * vec4(aPos, 1.0);
    gl_PointSize = max(uDot * aData.x, 1.0);
    vBright = aData.y * min(uDot * aData.x, 1.0);
}
"""

PARTICLE = """#version 330 core
in float vBright;
out vec4 fColor;
void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    fColor = vec4(0.88, 0.94, 1.0, vBright * (1.0 - smoothstep(0.5, 1.0, d)));
}
"""

ROPE = """#version 330 core
in float vAcross;
in vec3 vPos;
out vec4 fColor;
uniform vec3 uColor;
void main() { fColor = vec4(uColor, 0.85 * (1.0 - smoothstep(0.55, 1.0, abs(vAcross)))); }
"""

CASING = """#version 330 core
in vec3 vPos;
in vec3 vWay;
in float vAlong;
in float vAcross;
in float vPixel;
out vec4 fColor;
uniform vec3 uLight, uDark;
uniform float uHead;  // height of the sea bed at the wellhead: the casing ends there

// the inside of the back half of a tube: lit from the left, so its right side is the bright one
void main() {
    if (vPos.y > uHead) discard;
    float v = vAcross * (vWay.y >= 0.0 ? -1.0 : 1.0);  // left to right
    float t = smoothstep(-1.0, 0.95, v);
    vec3 color = mix(uDark, uLight, t * t * (0.55 + 0.45 * t));
    color += 0.10 * exp(-pow((v - 0.72) / 0.12, 2.0));
    color *= 1.0 - 0.55 * smoothstep(0.90, 1.0, abs(v)) * step(v, 0.0);
    float cover = 1.0 - smoothstep(1.0 - 1.5 * vPixel, 1.0, abs(vAcross));
    fColor = vec4(color, cover);
}
"""

PIPE = """#version 330 core
in vec3 vPos;
in vec3 vWay;
in float vAlong;
in float vAcross;
in float vRadius;
in float vPixel;
out vec4 fColor;
uniform mat4 uView;
uniform vec3 uEye;
uniform sampler2D uStations;  // rows: the patterns, the units and the holdup, the levels
uniform float uLength;        // drawn length of the line
uniform float uShift;         // slug units the flow has moved
uniform vec3 uLiquid, uGas, uWall, uGlow, uJoint;
uniform vec4 uWell;           // the well, along the line: from, to, spacing of the joints, how thick they are
""" + NOISE + """
const int LIQUID = 0, GAS = 1, BUBBLE = 2, SLUG = 3, STRATIFIED = 4, ANNULAR = 5, MIST = 6, TRANSITION = 7;
""" + _SUN + """

float V, FRONT, PX, LEVEL, LEAN;  // across; half the depth of the tube there; radii in a pixel; 1 when level, 0 upright
vec2 UP;                          // the way up in the section (across, towards the eye), of length 1
vec3 LAMP, SHINE;                 // the light and its reflection to the eye: (across, towards the eye, along)

vec4 row(int k, float along) {    // between two stations
    float at = clamp(along / uLength, 0.0, 1.0) * float(textureSize(uStations, 0).x - 1);
    int i = int(at), last = textureSize(uStations, 0).x - 1;
    vec4 a = texelFetch(uStations, ivec2(i, k), 0), b = texelFetch(uStations, ivec2(min(i + 1, last), k), 0);
    return mix(a, b, at - float(i));
}

vec3 gas(vec3 normal, float film) {
    float d = dot(normal, LAMP) * 0.5 + 0.5;
    vec3 color = uGas * (0.70 + 0.32 * d);
    vec2 across = normalize(normal.xy + vec2(1e-5, 0.0));   // a line of light along the pipe, and a spot at the nose
    float line = pow(max(dot(across, normalize(SHINE.xy)), 0.0), 90.0) * (1.0 - smoothstep(0.35, 0.95, abs(normal.z)));
    color += vec3(0.30) * line + vec3(0.32) * pow(max(dot(normal, SHINE), 0.0), 60.0);
    color = mix(color, vec3(1.0), 0.10);
    return mix(uLiquid * 0.92, color, exp(-1.05 * max(film, 0.0)));
}

vec3 liquid() {
    vec3 color = uLiquid * (0.50 + 0.56 * pow(FRONT, 0.75));
    return color * (0.93 + 0.12 * (dot(vec3(V, FRONT, 0.0), LAMP) * 0.5 + 0.5));
}

// one layer of small bubbles, still in their slug unit: `x` from its start, `size` wide cells
// (`rise`: 1 when they gather at the top of a level pipe, -1 at its bottom)
vec3 specks(vec3 base, float x, float unit, float room, float many, float size, float depth, float rise, vec3 tone) {
    float cols = max(floor(room / size), 1.0), wide = room / cols;
    float raised = 0.5 * hash(vec2(size, unit)), lane = floor((V + 1.0) / size + raised);
    float slid = hash(vec2(lane, unit * 7.1 + size));       // each row starts at a place of its own
    vec2 g = vec2(x / wide + slid, (V + 1.0) / size + raised);
    vec2 id = floor(g);
    vec2 key = id + vec2(unit * 13.7, size * 517.0);
    float r = size * (0.16 + 0.26 * hash(key + 3.1) * hash(key + 8.7));
    vec2 free = 0.5 - r / vec2(wide, size);
    vec2 centre = 0.5 + (vec2(hash(key), hash(key + 5.3)) - 0.5) * 2.0 * max(free, 0.0);
    float across = (id.y + centre.y - raised) * size - 1.0, away = (id.x + centre.x - slid) * wide;
    if (away < r || away > room - r) return base;           // it would be cut by the end of the unit
    float high = across * UP.x + 0.35 * UP.y;
    float chance = many * mix(1.0, 0.20 + 1.6 * smoothstep(-0.8, 0.9, high * rise), LEVEL * abs(rise));
    if (hash(key + 1.9) > chance || abs(across) + r > 0.97) return base;
    vec2 d = (g - id - centre) * vec2(wide, size) / r;
    float m = length(d), soft = PX / r;
    float body = 1.0 - smoothstep(1.0 - soft, 1.0 + soft, m);
    float rim = smoothstep(0.45, 0.85, m);
    float glint = 1.0 - smoothstep(0.10, 0.42, length(d - vec2(-0.30, 0.34)));
    float show = mix(0.24 + 0.55 * rim + 0.55 * glint, 0.62, smoothstep(0.35, 0.9, soft));  // too small to tell its rim
    show *= clamp(1.5 / soft, 0.0, 1.0);
    return mix(base, tone, clamp(show * body * (1.0 - 0.55 * depth), 0.0, 1.0));
}

vec3 bubbles(vec3 base, float x, float unit, float room, float many) {
    vec3 tone = mix(uGas, vec3(1.0), 0.25);
    base = specks(base, x, unit, room, many * 0.75, 0.30, 0.65, 1.0, tone);
    base = specks(base, x + 0.1, unit, room, many * 0.90, 0.21, 0.30, 1.0, tone);
    return specks(base, x, unit, room, many, 0.145, 0.0, 1.0, tone);
}

vec3 drops(vec3 base, float x, float unit, float room, float many) {
    base = specks(base, x, unit, room, many * 0.7, 0.24, 0.45, -0.5, uLiquid);
    return specks(base, x, unit, room, many, 0.16, 0.0, -0.5, uLiquid * 1.05);
}

// the radius of a long bubble at `x` from its tail, and how fast it changes
float bullet(float x, float size, float widest, out float slope) {
    float nose = min(mix(1.35, 1.75, LEVEL), 0.85 * size);
    float q = clamp((size - x) / nose, 0.0, 1.0);
    float e = sqrt(q * (2.0 - q));
    slope = q < 1.0 ? widest * (1.0 - q) / max(e, 0.16) / nose : 0.0;
    float t = clamp(x / 0.30, 0.0, 1.0);
    return widest * e * mix(0.90, 1.0, sqrt(t * (2.0 - t)));
}

vec3 slug(float along) {
    vec4 cell = row(1, along);
    float phase = cell.x - uShift, unit = floor(phase), room = cell.y / vRadius;
    float x = (phase - unit) * room;
    float size = room * clamp(cell.w * (0.92 + 0.16 * hash(vec2(unit, 2.0))), 0.12, 0.9);
    float widest = mix(0.84, 0.80, LEVEL), lift = smoothstep(0.10, 0.62, LEVEL);
    float slope, depth = 0.0, at = x, radius = 0.0;
    vec2 centre = vec2(0.0);
    for (int k = 0; k < 2; ++k) {  // the ray leans along the pipe: look again where it meets the bubble
        radius = bullet(at, size, widest, slope);
        centre = UP * max(1.0 - radius - 0.012, 0.0) * lift;
        float d = V - centre.x;
        depth = centre.y + sqrt(max(radius * radius - d * d, 0.0));
        at = x + LEAN * depth;
    }
    float d = V - centre.x;
    float behind = smoothstep(mix(0.55, 0.30, LEVEL), 1.0, (x - size) / max(room - size, 0.1));  // the wake of the next one
    vec3 color = bubbles(liquid(), x, unit, room, (0.10 + 0.9 * (1.0 - cell.z)) * (0.16 + 0.60 * behind));
    float ragged = 0.22 * (noise(vec2(V * 5.0, unit * 3.7)) - 0.5) * LEVEL;
    float tail = smoothstep(-0.03, mix(0.14, 0.42, LEVEL), at + ragged);
    float inside = tail * (1.0 - smoothstep(-PX, PX * 0.6, abs(d) - radius)) * step(at, size);
    vec2 n = vec2(d, sqrt(max(radius * radius - d * d, 0.0))) / max(radius, 1e-3);
    vec3 normal = normalize(vec3(n, slope));
    vec3 pocket = gas(normal, FRONT - depth);
    pocket *= 1.0 - 0.10 * (1.0 - smoothstep(0.0, 1.2, at));
    return mix(color, pocket, inside);
}

vec3 stratified(float along) {
    vec4 cell = row(1, along);
    float x = (cell.x - uShift) * cell.y / vRadius;
    float level = row(2, along).x + 0.030 * sin(x * 1.7) + 0.022 * sin(x * 3.1 + 1.0);
    float front = V * UP.x + FRONT * UP.y, back = V * UP.x - FRONT * UP.y;
    vec3 wet = liquid();
    if (front < level && back < level) return wet;
    vec3 air = gas(vec3(V, FRONT, 0.0), 0.0) * 0.96;
    air = mix(air, uLiquid, 0.10);
    float soft = PX * max(abs(UP.x), 0.2);
    if (abs(UP.y) < 0.02) return mix(wet, air, smoothstep(level - soft, level + soft, V * UP.x));
    if (front < level) return mix(wet, air, smoothstep(level - soft, level, front));
    if (back > level) return air;
    float w = (level - V * UP.x) / UP.y;                  // the ray meets the surface of the liquid from above
    vec3 top = uLiquid * (1.12 + 0.16 * noise(vec2(x * 2.2, w * 3.0))) + 0.05;
    float seen = smoothstep(0.0, soft * 2.0, front - level) * smoothstep(0.0, soft * 2.0, level - back);
    return mix(front - level < level - back ? wet : air, mix(top, air, 0.12), seen);
}

vec3 annular(float along) {
    vec4 cell = row(1, along);
    float phase = cell.x - uShift, unit = floor(phase), room = cell.y / vRadius, x = phase * room;
    float core = row(2, along).y;
    float turn = atan(V, FRONT);
    float wave = 0.055 * (noise(vec2(x * 0.9, turn * 1.3)) - 0.5) * 2.0 + 0.03 * sin(x * 1.3 + 2.0 * turn);
    float radius = clamp(core + wave, 0.2, 0.97);
    vec2 centre = UP * (1.0 - core) * 0.62 * smoothstep(0.1, 0.8, LEVEL);
    float d = V - centre.x, depth = centre.y + sqrt(max(radius * radius - d * d, 0.0));
    vec3 normal = normalize(vec3(d, max(depth - centre.y, 0.0), 0.10 * sin(x * 2.1 + turn)));
    vec3 pocket = gas(normal, (FRONT - depth) * 1.5);
    pocket = drops(pocket, (phase - unit) * room, unit, room, 0.26);
    float ripple = smoothstep(0.62, 0.80, noise(vec2(x * 0.62, turn * 0.7 + 4.0)));  // thicker waves on the film
    pocket = mix(pocket, uLiquid * 0.98, 0.34 * ripple);
    return mix(liquid(), pocket, 1.0 - smoothstep(-PX, PX, abs(d) - radius));
}

vec3 churn(float along) {  // torn pockets of gas
    vec4 cell = row(1, along);
    float x = (cell.x - uShift) * cell.y / vRadius;
    vec2 p = vec2(x * 0.62, V * 1.15);
    p += 0.75 * vec2(noise(p * 1.7 + 3.0), noise(p * 1.7 + 11.0));
    float n = 0.68 * noise(p * 1.35) + 0.32 * noise(p * 3.1 + 7.0);
    float cut = mix(0.66, 0.34, 1.0 - cell.z), soft = max(0.05, PX * 0.6);
    float inside = smoothstep(cut - soft, cut + soft, n) * (1.0 - smoothstep(0.86, 0.97, abs(V)));
    float edge = clamp((n - cut) * 7.0, 0.0, 1.0);
    float unit = floor(cell.x - uShift), room = cell.y / vRadius;
    vec3 color = bubbles(liquid(), (cell.x - uShift - unit) * room, unit, room, 0.42);
    return mix(color, gas(normalize(vec3(V * 0.8, 0.35 + edge, 0.4 * (noise(p * 3.0) - 0.5))), (1.0 - edge) * 0.8), inside);
}

vec3 blend(float held) { return mix(uGas, uLiquid, held) * (0.62 + 0.42 * FRONT); }

vec3 unknown(float along) {  // only the holdup is known: a blend of the two, hatched
    vec3 color = mix(blend(row(1, along).z), vec3(dot(blend(row(1, along).z), vec3(0.33))), 0.35);
    float line = abs(fract((vAlong / vRadius + V) * 0.55) - 0.5);
    return color * (1.0 - 0.20 * (1.0 - smoothstep(0.10, 0.10 + PX, line)));
}

vec3 pattern(int kind, float along) {
    vec4 cell = row(1, along);
    float phase = cell.x - uShift, unit = floor(phase), room = cell.y / vRadius, x = (phase - unit) * room;
    if (kind == SLUG) return slug(along);
    if (kind == BUBBLE) return bubbles(liquid(), x, unit, room, 0.22 + 0.75 * clamp(1.0 - cell.z, 0.0, 0.6) / 0.6);
    if (kind == STRATIFIED) return stratified(along);
    if (kind == ANNULAR) return annular(along);
    if (kind == LIQUID) return liquid();
    if (kind == GAS) return gas(vec3(V, FRONT, 0.0), 0.0);
    if (kind == MIST) return drops(gas(vec3(V, FRONT, 0.0), 0.0), x, unit, room, 0.62);
    if (kind == TRANSITION) return churn(along);
    return unknown(along);
}

void main() {
    vec3 way = normalize(vWay), eye = normalize(uEye - vPos);
    float along = dot(eye, way), turned = sqrt(max(1.0 - along * along, 1e-4));
    vec3 near = (eye - way * along) / turned, side = cross(near, way);
    V = clamp(vAcross, -1.0, 1.0);
    FRONT = sqrt(max(1.0 - V * V, 0.0));
    PX = vPixel;
    LEVEL = sqrt(max(1.0 - way.y * way.y, 0.0));
    UP = LEVEL > 0.02 ? normalize(vec2(side.y, near.y)) : vec2(1.0, 0.0);
    LEAN = clamp(along / turned, -1.5, 1.5);
    LAMP = vec3(dot(SUN, side), dot(SUN, near), dot(SUN, way));
    SHINE = normalize(LAMP + vec3(0.0, 1.0, 0.0));

    ivec2 size = textureSize(uStations, 0);
    vec4 what = texelFetch(uStations, ivec2(int(clamp(vAlong / uLength, 0.0, 1.0) * float(size.x - 1) + 0.5), 0), 0);
    vec3 color = pattern(int(what.x), vAlong);
    if (what.z > 0.0) color = mix(color, pattern(int(what.y), vAlong), what.z);
    float held = row(1, vAlong).z;
    color = mix(blend(held), color, 1.0 - smoothstep(0.28, 0.62, PX));  // too thin to see inside

    // the joints of the tubing, and the glass
    if (vAlong > uWell.x && vAlong < uWell.y) {
        float at = abs(fract((vAlong + LEAN * FRONT * vRadius) / uWell.z + 0.5) - 0.5) * uWell.z / vRadius;
        float band = (1.0 - smoothstep(uWell.w, uWell.w + PX, at)) * (1.0 - smoothstep(0.15, 0.4, PX));
        color = mix(color, uJoint * (0.72 + 0.35 * FRONT), band);
    }
    color += vec3(0.20) * pow(max(dot(vec3(V, FRONT, 0.0), SHINE), 0.0), 160.0);
    float a = abs(vAcross), line = max(0.055, PX), seen = 1.0 - smoothstep(0.22, 0.5, PX);
    color = mix(color, uWall * 0.9, 0.55 * seen * smoothstep(1.0 - 2.2 * line, 1.0 - line, a));
    color = mix(color, uGlow, 0.85 * seen * smoothstep(1.0 - 1.1 * line, 1.0 - 0.3 * line, a));
    float cover = 1.0 - smoothstep(1.0, 1.0 + max(0.05, PX), a);
    if (cover <= 0.004) discard;
    fColor = vec4(color, cover);
    vec4 at = uView * vec4(vPos + near * FRONT * vRadius, 1.0);
    gl_FragDepth = at.z / at.w * 0.5 + 0.5;
}
"""
