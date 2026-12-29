#include <algorithm>
#include <cmath>

#include <gman/gmanbsdf.h>
#include <gman/gmanloadable.h>
#include <gman/gmanshaderparams.h>
#include <gman/gmanshadingnormal.h>
#include <gman/gmansurfaceshader.h>

namespace gmanshader {
namespace {

struct V3 {
  double x, y, z;
};

V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
V3 operator*(V3 a, double f) { return {a.x * f, a.y * f, a.z * f}; }
double dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3 cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
V3 unit(V3 a) {
  double const l = std::sqrt(dot(a, a));
  return l > 1e-12 ? a * (1.0 / l) : V3{0, 0, 0};
}
double smooth(double e0, double e1, double x) {
  double const t = std::clamp((x - e0) / (e1 - e0), 0.0, 1.0);
  return t * t * (3.0 - 2.0 * t);
}

struct Ding {
  double mask = 0.0;
  double floor = 0.0;
  V3 tilt{0, 0, 0};
};

struct Sliver {
  double mask = 0.0;
  V3 tilt{0, 0, 0};
};

struct Vein {
  double mask = 0.0;
  double height = 0.0;
};

struct Mark {
  double vein = 0.0;
  double ding = 0.0;
  double sliver = 0.0;
  double pale = 0.0;
  double floor = 0.0;
  V3 tilt{0, 0, 0};
};

} // namespace

class marbleworn : public GMANSurfaceShader {
public:
  explicit marbleworn(GMANParameterList const& pl)
      : ka(getFloatParam(pl, RI_KA, 1.0f)), kd(getFloatParam(pl, RI_KD, 0.5f)), ks(getFloatParam(pl, RI_KS, 0.5f)),
        roughness(getFloatParam(pl, RI_ROUGHNESS, 0.1f)), eta(getEtaParam(pl)),
        dings(getFloatParam(pl, "dings", 0.0f)),
        dingcell(getFloatParam(pl, "dingcell", 0.25f)), dingrmin(getFloatParam(pl, "dingrmin", 0.012f)),
        dingrmax(getFloatParam(pl, "dingrmax", 0.05f)), dingalpha(getFloatParam(pl, "dingalpha", 2.0f)),
        dingaspect(getFloatParam(pl, "dingaspect", 2.0f)), dingslope(getFloatParam(pl, "dingslope", 0.9f)),
        dingpale(getFloatParam(pl, "dingpale", 0.5f)), dingalbedo(getFloatParam(pl, "dingalbedo", 0.99f)),
        dingocc(getFloatParam(pl, "dingocc", 0.25f)), dingrim(getFloatParam(pl, "dingrim", 0.8f)),
        dingpow(getFloatParam(pl, "dingpow", 1.0f)), dingjag(getFloatParam(pl, "dingjag", 0.0f)), slivers(getFloatParam(pl, "slivers", 0.0f)),
        slivercell(getFloatParam(pl, "slivercell", 0.15f)), sliverlmin(getFloatParam(pl, "sliverlmin", 0.025f)),
        sliverlmax(getFloatParam(pl, "sliverlmax", 0.07f)), sliveralpha(getFloatParam(pl, "sliveralpha", 2.0f)),
        sliverwidth(getFloatParam(pl, "sliverwidth", 0.004f)),
        sliverpale(getFloatParam(pl, "sliverpale", 0.8f)), sliverks(getFloatParam(pl, "sliverks", 0.3f)),
        sliverrough(getFloatParam(pl, "sliverrough", 0.15f)), sliverslope(getFloatParam(pl, "sliverslope", 0.0f)),
        sliveraspect(getFloatParam(pl, "sliveraspect", 0.0f)),
        markx(getFloatParam(pl, "markx", 0.0f)), marky(getFloatParam(pl, "marky", 0.0f)),
        markz(getFloatParam(pl, "markz", 0.0f)), markr(getFloatParam(pl, "markr", 0.0f)),
        showmask(getFloatParam(pl, "showmask", 0.0f)), curvemin(getFloatParam(pl, "curvemin", 0.08f)), curvemax(getFloatParam(pl, "curvemax", 0.35f)),
        curverough(getFloatParam(pl, "curverough", 0.0f)),
        curvedark(getFloatParam(pl, "curvedark", 0.0f)), lo(getColorParam(pl, "lo", GMANColor(-3.0f, 15.0f, -3.0f))),
        span(getFloatParam(pl, "span", 6.0f)), veins(getFloatParam(pl, "veins", 1.0f)),
        veinspacing(getFloatParam(pl, "veinspacing", 2.5f)), veinwidth(getFloatParam(pl, "veinwidth", 0.06f)),
        veinwarp(getFloatParam(pl, "veinwarp", 1.8f)), veinslope(getFloatParam(pl, "veinslope", 0.12f)),
        veincolor(getColorParam(pl, "veincolor", GMANColor(0.68f, 0.69f, 0.71f))) {}

  GMANColor computeCi(GMANSurfaceEnv const& se) const override {
    Mark const d = markAt(se);
    if (showmask == 3.0f) {
      RtFloat const g = RtFloat(curvature(se));
      return GMANColor(g, g, g);
    }
    if (showmask == 2.0f) {
      V3 const p = objectPoint(se);
      return GMANColor(RtFloat((p.x - lo.getRed()) / span), RtFloat((p.y - lo.getGreen()) / span),
                       RtFloat((p.z - lo.getBlue()) / span));
    }
    if (showmask != 0.0f) return GMANColor(RtFloat(d.ding), RtFloat(d.sliver), RtFloat(d.vein));
    GMANVector const nf = se.faceforward(shadingNormal(se, d), se.I, se.Ng);
    GMANVector toViewer(-se.I.getX(), -se.I.getY(), -se.I.getZ());
    toViewer = gman::normalized(toViewer).value_or(toViewer);
    double const occ = 1.0 - dingocc * d.floor;
    GMANColor const dl = (se.ambient() * ka + se.indirectDiffuse() * kd) * RtFloat(occ) + se.diffuse(nf) * kd;
    GMANColor const s = se.specular(nf, toViewer, rough(se, d)) * spec(d);
    GMANColor const c = albedo(se, d);
    return GMANColor(RtFloat(se.Os.getRed() * (c.getRed() * dl.getRed() + s.getRed())),
                     RtFloat(se.Os.getGreen() * (c.getGreen() * dl.getGreen() + s.getGreen())),
                     RtFloat(se.Os.getBlue() * (c.getBlue() * dl.getBlue() + s.getBlue())));
  }

  GMANColor computeOi(GMANSurfaceEnv const& se) const override { return se.Os; }

  gman::BSDF bsdf(GMANSurfaceEnv const& se) const override {
    Mark const d = markAt(se);
    gman::BSDFBuilder builder(shadingNormal(se, d));
    RtFloat const k = spec(d);
    addPlasticLobes(builder, clampAlbedo(albedo(se, d) * kd), clampAlbedo(GMANColor(k, k, k)), rough(se, d), eta);
    return builder.build();
  }

private:
  GMANVector unitN(GMANSurfaceEnv const& se) const {
    GMANVector n(se.N.getX(), se.N.getY(), se.N.getZ());
    return gman::normalized(n).value_or(n);
  }

  double curvature(GMANSurfaceEnv const& se) const {
    V3 const n = unit({se.N.getX(), se.N.getY(), se.N.getZ()});
    V3 const ng = unit({se.Ng.getX(), se.Ng.getY(), se.Ng.getZ()});
    double const angle = std::acos(std::clamp(std::abs(dot(n, ng)), 0.0, 1.0));
    return smooth(curvemin, curvemax, angle);
  }

  V3 objectPoint(GMANSurfaceEnv const& se) const {
    GMANPoint const o = se.transform("object", GMANPoint(se.P));
    return {o.getX(), o.getY(), o.getZ()};
  }

  V3 objectNormal(GMANSurfaceEnv const& se) const {
    GMANVector const n = unitN(se);
    GMANNormal const o = se.ntransform("object", GMANNormal(n.getX(), n.getY(), n.getZ()));
    return unit({o.getX(), o.getY(), o.getZ()});
  }

  GMANVector toCamera(GMANSurfaceEnv const& se, V3 o) const {
    return se.vtransform("object", "current", GMANVector(RtFloat(o.x), RtFloat(o.y), RtFloat(o.z)));
  }

  double rnd(GMANSurfaceEnv const& se, double i, double j, double k, int salt) const {
    double const u = se.cellnoise(GMANPoint(RtFloat(i + 0.5 + 131.0 * salt), RtFloat(j + 0.5 + 71.0 * salt),
                                            RtFloat(k + 0.5 + 37.0 * salt)));
    return std::clamp(0.5 * (u + 1.0), 0.0, 1.0 - 1e-9);
  }

  void dingFrom(GMANSurfaceEnv const& se, V3 p, V3 n, V3 v, double r0, double squash, V3 g, V3 salt, Ding& out) const {
    double const dn = dot(v, n);
    if (dot(v, v) >= r0 * r0 || std::abs(dn) >= 0.7 * r0) return;
    double const r = std::sqrt(r0 * r0 - dn * dn);
    V3 const a = unit(g - n * dot(g, n));
    V3 const b = cross(n, a);
    V3 const vt = v - n * dn;
    double const x = dot(vt, a) / r, y = dot(vt, b) * squash / r;
    double const k0 = 1.0 / (0.35 * r0);
    double const jit = 2.0 * se.noise(GMANPoint(RtFloat(p.x * k0 + salt.x), RtFloat(p.y * k0 + salt.y),
                                                RtFloat(p.z * k0 + salt.z))) - 1.0;
    double const rho = std::sqrt(x * x + y * y) * (1.0 + dingjag * jit);
    if (rho >= 1.0) return;
    double const m = 1.0 - smooth(std::min(0.85, double(dingrim)), 1.0, rho);
    if (m <= out.mask) return;
    V3 const inward = unit(a * (-x) + b * (-y * squash));
    out.mask = m;
    out.floor = 1.0 - rho * rho;
    out.tilt = inward * (dingslope * std::pow(rho, double(dingpow)) * (1.0 - smooth(dingrim, 1.0, rho)));
  }

  Ding dingAt(GMANSurfaceEnv const& se) const {
    Ding out;
    if (dings <= 0.0f && markr <= 0.0f) return out;
    V3 const p = objectPoint(se), n = objectNormal(se);
    if (markr > 0.0f) dingFrom(se, p, n, p - V3{markx, marky, markz}, markr, 1.25, V3{1.0, 0.4, 0.2}, V3{3.0, 1.0, 2.0}, out);
    if (dings <= 0.0f) return out;
    double const c = dingcell;
    double const fi = std::floor(p.x / c), fj = std::floor(p.y / c), fk = std::floor(p.z / c);
    for (int di = -1; di <= 1; ++di)
      for (int dj = -1; dj <= 1; ++dj)
        for (int dk = -1; dk <= 1; ++dk) {
          double const i = fi + di, j = fj + dj, k = fk + dk;
          if (rnd(se, i, j, k, 1) >= dings) continue;
          V3 const v = p - V3{i + rnd(se, i, j, k, 2), j + rnd(se, i, j, k, 3), k + rnd(se, i, j, k, 4)} * c;
          double const r0 = std::min(double(dingrmax), dingrmin * std::pow(1.0 - rnd(se, i, j, k, 5), -1.0 / dingalpha));
          double const squash = 1.0 + (dingaspect - 1.0) * rnd(se, i, j, k, 6);
          V3 const g{2.0 * rnd(se, i, j, k, 7) - 1.0, 2.0 * rnd(se, i, j, k, 8) - 1.0, 2.0 * rnd(se, i, j, k, 9) - 1.0};
          dingFrom(se, p, n, v, r0, squash, g, V3{7.0 * i, 5.0 * j, 3.0 * k}, out);
        }
    return out;
  }

  Sliver sliverAt(GMANSurfaceEnv const& se) const {
    Sliver out;
    if (slivers <= 0.0f) return out;
    V3 const p = objectPoint(se), n = objectNormal(se);
    double const c = slivercell;
    double const fi = std::floor(p.x / c), fj = std::floor(p.y / c), fk = std::floor(p.z / c);
    for (int di = -1; di <= 1; ++di)
      for (int dj = -1; dj <= 1; ++dj)
        for (int dk = -1; dk <= 1; ++dk) {
          double const i = fi + di, j = fj + dj, k = fk + dk;
          if (rnd(se, i, j, k, 21) >= slivers) continue;
          V3 const v = p - V3{i + rnd(se, i, j, k, 22), j + rnd(se, i, j, k, 23), k + rnd(se, i, j, k, 24)} * c;
          double const len = std::min(double(sliverlmax),
                                      sliverlmin * std::pow(1.0 - rnd(se, i, j, k, 25), -1.0 / sliveralpha));
          double const half = 0.5 * len;
          double const along = dot(v, v) / (half * half);
          if (along >= 1.0) continue;
          V3 const q = unit({2.0 * rnd(se, i, j, k, 26) - 1.0, 2.0 * rnd(se, i, j, k, 27) - 1.0,
                             2.0 * rnd(se, i, j, k, 28) - 1.0});
          V3 const across = q - n * dot(q, n);
          double const steep = std::sqrt(dot(across, across));
          double const graze = std::abs(dot(v, n)) / half;
          double const cut = (1.0 - along) * smooth(0.4, 0.7, steep) * (1.0 - smooth(0.35, 0.6, graze));
          if (cut <= 0.0) continue;
          double const w0 = sliverwidth * (0.6 + 0.8 * rnd(se, i, j, k, 30));
          double const wid = (sliveraspect > 0.0f ? std::min(w0, len / sliveraspect) : w0) * std::sqrt(cut);
          double const y = dot(v, q) / (steep * wid);
          if (std::abs(y) >= 1.0) continue;
          double const m = cut * (1.0 - smooth(0.2, 1.0, std::abs(y)));
          if (m <= out.mask) continue;
          out.mask = m;
          out.tilt = unit(across) * ((y > 0.0 ? -1.0 : 1.0) * sliverslope * smooth(0.0, 0.3, std::abs(y)) * m);
        }
    return out;
  }

  double noiseAt(GMANSurfaceEnv const& se, V3 p, double freq, double salt) const {
    return se.noise(GMANPoint(RtFloat(p.x * freq + salt), RtFloat(p.y * freq + 1.7 * salt), RtFloat(p.z * freq + 2.3 * salt)));
  }

  Vein veinFamily(GMANSurfaceEnv const& se, V3 p, V3 axis, double spacing, double width, double salt) const {
    double const warp = (noiseAt(se, p, 0.45, salt) - 0.5) + 0.45 * (noiseAt(se, p, 1.2, salt + 11.3) - 0.5) +
                        0.06 * (noiseAt(se, p, 4.0, salt + 23.9) - 0.5);
    double const s = (dot(p, unit(axis)) + 2.0 * veinwarp * warp) / spacing;
    double const dist = std::abs(s - std::floor(s) - 0.5) * spacing;
    double const w = width * (0.4 + 1.6 * noiseAt(se, p, 1.3, salt + 37.1));
    if (dist >= 3.0 * w) return {};
    double const fade = smooth(0.35, 0.6, noiseAt(se, p, 0.35, salt + 51.7));
    double const core = 1.0 - smooth(0.0, 1.0, dist / w);
    double const halo = 0.4 * (1.0 - smooth(0.0, 3.0, dist / w));
    return {fade * std::max(core, halo), -fade * w * veinslope * (1.0 - smooth(0.0, 1.0, dist / w))};
  }

  Vein veinField(GMANSurfaceEnv const& se, V3 p) const {
    Vein const a = veinFamily(se, p, V3{0.55, 0.75, 0.35}, veinspacing, veinwidth, 3.1);
    Vein const b = veinFamily(se, p, V3{-0.7, 0.4, 0.6}, 0.6 * veinspacing, 0.45 * veinwidth, 71.9);
    return {std::max(a.mask, 0.6 * b.mask), a.height + 0.6 * b.height};
  }

  Vein veinAt(GMANSurfaceEnv const& se, V3& tilt) const {
    if (veins <= 0.0f || veinspacing <= 0.0f || veinwidth <= 0.0f) return {};
    V3 const p = objectPoint(se), n = objectNormal(se);
    Vein out = veinField(se, p);
    out.mask = std::clamp(double(veins), 0.0, 1.0) * out.mask;
    if (veinslope != 0.0f) {
      double const e = 0.2 * veinwidth;
      V3 const g = V3{veinField(se, p + V3{e, 0, 0}).height - out.height, veinField(se, p + V3{0, e, 0}).height - out.height,
                      veinField(se, p + V3{0, 0, e}).height - out.height} *
                   (1.0 / e);
      tilt = (n * dot(g, n) - g) * std::clamp(double(veins), 0.0, 1.0);
    }
    return out;
  }

  Mark markAt(GMANSurfaceEnv const& se) const {
    Ding const d = dingAt(se);
    Sliver const s = sliverAt(se);
    Mark out;
    out.ding = d.mask;
    out.sliver = s.mask;
    out.pale = std::max(dingpale * d.mask, sliverpale * s.mask);
    out.floor = d.floor;
    V3 veinTilt{0, 0, 0};
    out.vein = veinAt(se, veinTilt).mask;
    out.tilt = d.tilt + s.tilt + veinTilt;
    return out;
  }

  RtFloat spec(Mark const& d) const { return RtFloat(ks + (sliverks - ks) * d.sliver); }
  RtFloat rough(GMANSurfaceEnv const& se, Mark const& d) const {
    double const base = roughness + curverough * curvature(se);
    return RtFloat(base + (sliverrough - base) * d.sliver);
  }

  GMANColor albedo(GMANSurfaceEnv const& se, Mark const& d) const {
    double const w = d.pale;
    double const white = dingalbedo / kd;
    double const keep = curvedark > 0.0f ? 1.0 - curvedark * curvature(se) * (1.0 - w) : 1.0;
    double const v = d.vein;
    double const red = se.Cs.getRed() * (1 - v) + veincolor.getRed() * v;
    double const green = se.Cs.getGreen() * (1 - v) + veincolor.getGreen() * v;
    double const blue = se.Cs.getBlue() * (1 - v) + veincolor.getBlue() * v;
    return GMANColor(RtFloat((red * (1 - w) + white * w) * keep), RtFloat((green * (1 - w) + white * w) * keep),
                     RtFloat((blue * (1 - w) + white * w) * keep));
  }

  GMANVector shadingNormal(GMANSurfaceEnv const& se, Mark const& d) const {
    GMANVector const n = se.faceforward(unitN(se), se.I, se.Ng);
    if (dot(d.tilt, d.tilt) == 0.0) return n;
    GMANVector b = n + toCamera(se, d.tilt);
    b = gman::normalized(b).value_or(n);
    GMANVector const ng(se.Ng.getX(), se.Ng.getY(), se.Ng.getZ());
    return gman::ensureValidReflection(ng, -se.I, b);
  }

  RtFloat const ka, kd, ks, roughness, eta;
  RtFloat const dings, dingcell, dingrmin, dingrmax, dingalpha, dingaspect, dingslope, dingpale, dingalbedo, dingocc, dingrim, dingpow, dingjag;
  RtFloat const slivers, slivercell, sliverlmin, sliverlmax, sliveralpha, sliverwidth, sliverpale, sliverks,
      sliverrough, sliverslope, sliveraspect;
  RtFloat const markx, marky, markz, markr, showmask, curvemin, curvemax, curverough, curvedark;
  GMANColor const lo;
  RtFloat const span, veins, veinspacing, veinwidth, veinwarp, veinslope;
  GMANColor const veincolor;
};

} // namespace gmanshader

static GMANLoadableObjectInfo loadableInfo = {"Worn marble surface shader (prototype)", "venus",
                                              "Matte marble with rare slivers and placed chips, in object space."};

extern "C" GMAN_PLUGIN_EXPORT GMANLoadableObjectInfo* GMANGetLoadableInfo(void) { return &loadableInfo; }

extern "C" GMAN_PLUGIN_EXPORT GMANShader* GMANLoadShader(GMANParameterList const& parameters,
                                                         gman::TextureResolver const&) {
  return new gmanshader::marbleworn(parameters);
}

extern "C" GMAN_PLUGIN_EXPORT void GMANDestroyShader(GMANShader* shader) { delete shader; }
