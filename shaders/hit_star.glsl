// Hit star: a comic impact for a bonk, smack or tap-hit.
// One-shot, 16 frames at 30 fps, done by frame ~10. Layers: a jagged star (core) that slams in at full size on
// frame 1 (overshoot, a turn, a squash) and shrinks away; a white shock ring (flash) that thins out; four chunky
// impact wedges (sparks) launched at the hit.
#ifndef STAR_HOT
#define STAR_HOT vec3(1.0, 1.0, 1.0)
#endif
#ifndef STAR_MAIN
#define STAR_MAIN vec3(1.0, 0.86, 0.22)
#endif
#ifndef STAR_EDGE
#define STAR_EDGE vec3(0.96, 0.42, 0.14)
#endif
#ifndef SHOCK
#define SHOCK vec3(1.0, 1.0, 1.0)
#endif
#ifndef WEDGE_START
#define WEDGE_START 0.033                     // seconds; the wedges launch at the hit, one frame after the star
#endif

mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 P = cellUV(fragCoord);
    float px = cellPx();
    float t = iTime;
    float r = length(P);
    vec4 acc = vec4(0.0);

    // four chunky wedges, launched at the hit (frame 2): they fly out and shrink to nothing at full opacity,
    // fading only over the last 20% of their life
    float wedgeT = clamp((t - WEDGE_START) / 0.18, 0.0, 1.0);
    float wedgeK = step(WEDGE_START, t) * (1.0 - smoothstep(0.75, 1.0, wedgeT));
    float a = mod(atan(P.y, P.x) + PI / 4.0, PI / 2.0) - PI / 4.0;
    float wR = mix(0.25, 0.39, easeOut(wedgeT));
    float wLen = 0.085 * (1.0 - easeOut(wedgeT)) + 0.004;
    float along = r - wR;
    float halfW = (0.055 * (1.0 - clamp((along + wLen) / (2.0 * wLen), 0.0, 1.0)) + 0.01)
                * (1.0 - 0.6 * wedgeT);                                                     // tapers outward
    float dWedge = max(abs(a) * r - halfW, abs(along) - wLen);

    // shock ring: thins to nothing while it cools from white to the star colour, so it never fades to a grey ghost
    // (it stays thick for its first half, then thins quickly, so it never lingers as a thin line)
    float shockT = clamp(t / 0.16, 0.0, 1.0);
    float shockR = mix(0.20, 0.40, easeOut(shockT));
    float dShock = abs(r - shockR) - 0.038 * (1.0 - smoothstep(0.35, 1.0, shockT));
    over(acc, mix(SHOCK, STAR_MAIN, smoothstep(0.3, 0.9, shockT)), band(dShock, px) * step(t, 0.16));
    ink(acc, dWedge, wedgeK, px);                          // wedges over the ring, which would hide them
    over(acc, STAR_EDGE, band(dWedge, px) * wedgeK);

    // star: full size on frame 1, overshoot, turn and squash, then shrinks to nothing at full opacity by
    // frame ~10 (no fade, so no ghost or speck)
    float slam = 1.0 + 0.18 * (1.0 - smoothstep(0.0, 0.07, t));
    float s = 0.30 * slam * (1.0 - smoothstep(0.12, 0.30, t));
    vec2 q = rot(-0.3 * easeOut(t / 0.12)) * P;
    q.y /= 1.0 - 0.2 * life(t, 0.03, 0.10, 0.25);
    float starK = smoothstep(0.03, 0.06, s);
    float d = sdSpiky(q, 9.0, s, s * 0.58);
    ink(acc, d - 0.016, starK, px);
    over(acc, STAR_EDGE, band(d - 0.016, px) * starK);
    over(acc, STAR_MAIN, band(d, px) * starK);
    over(acc, STAR_HOT, band(sdSpiky(q, 9.0, s * 0.55, s * 0.34), px) * starK);

    fragColor = acc * cellFade(r);
}
