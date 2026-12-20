// SPDX-License-Identifier: MIT
#include <algorithm>
#include <cmath>

#include <gman/gmanbsdf.h>
#include <gman/gmanloadable.h>
#include <gman/gmanshaderparams.h>
#include <gman/gmanshadingnormal.h>
#include <gman/gmansurfaceshader.h>

namespace gmanshader {
namespace {

constexpr double kMinRadius = 1e-4;
constexpr double kMinSpan = 0.05;
constexpr double kSpanFloor = 0.1;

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
GMANColor mix(GMANColor const& a, GMANColor const& b, double m) {
  return GMANColor(RtFloat(a.getRed() * (1 - m) + b.getRed() * m), RtFloat(a.getGreen() * (1 - m) + b.getGreen() * m),
                   RtFloat(a.getBlue() * (1 - m) + b.getBlue() * m));
}

struct Frame {
  bool valid = false;
  V3 p{0, 0, 0};
  V3 n{0, 0, 0};
  double cosA = 1.0;
  double sinA = 0.0;
  double convex = 0.0;
  V3 toObject(V3 w) const { return {w.x * cosA - w.z * sinA, w.y, w.x * sinA + w.z * cosA}; }
  V3 toWorld(V3 o) const { return {o.x * cosA + o.z * sinA, o.y, -o.x * sinA + o.z * cosA}; }
};

struct Scar {
  double mask = 0.0;
  V3 tilt{0, 0, 0};
};

} // namespace

class marblescar : public GMANSurfaceShader {
public:
  explicit marblescar(GMANParameterList const& pl)
      : ka(getFloatParam(pl, RI_KA, 1.0f)), kd(getFloatParam(pl, RI_KD, 0.5f)), ks(getFloatParam(pl, RI_KS, 0.5f)),
        roughness(getFloatParam(pl, RI_ROUGHNESS, 0.1f)), eta(getEtaParam(pl)),
        pale(getFloatParam(pl, "pale", 0.85f)), scaralbedo(getFloatParam(pl, "scaralbedo", 0.97f)),
        glintks(getFloatParam(pl, "glintks", 0.6f)), glintrough(getFloatParam(pl, "glintrough", 0.12f)),
        tiltmin(getFloatParam(pl, "tiltmin", 0.3f)), tiltmax(getFloatParam(pl, "tiltmax", 0.8f)),
        cell(getFloatParam(pl, "cell", 0.25f)), density(getFloatParam(pl, "density", 2.5f)),
        lmin(getFloatParam(pl, "lmin", 0.03f)), lmax(getFloatParam(pl, "lmax", 0.1f)),
        alpha(getFloatParam(pl, "alpha", 2.5f)), wmin(getFloatParam(pl, "wmin", 0.006f)),
        aspect(getFloatParam(pl, "aspect", 8.0f)), front(getColorParam(pl, "front", GMANColor(0.0f, 1.0f, -0.6f))),
        frontbias(getFloatParam(pl, "frontbias", 0.8f)), clusterscale(getFloatParam(pl, "clusterscale", 0.8f)),
        cluster(getFloatParam(pl, "cluster", 0.7f)), curvelo(getFloatParam(pl, "curvelo", 0.3f)),
        curvehi(getFloatParam(pl, "curvehi", 0.55f)), showweight(getFloatParam(pl, "showweight", 0.0f)) {}

  GMANColor computeCi(GMANSurfaceEnv const& se) const override {
    Frame const f = frame(se);
    if (showweight != 0.0f) {
      RtFloat const w = f.valid ? RtFloat(weight(se, f)) : RtFloat(0);
      return GMANColor(w, w, w);
    }
    GMANVector const n0 = unitN(se);
    GMANVector toViewer(-se.I.getX(), -se.I.getY(), -se.I.getZ());
    toViewer = gman::normalized(toViewer).value_or(toViewer);
    GMANVector const nf = se.faceforward(n0, se.I, se.Ng);
    GMANColor const amb = se.ambient() * ka + se.indirectDiffuse() * kd;
    GMANColor const d0 = amb + se.diffuse(nf) * kd;
    GMANColor const s0 = se.specular(nf, toViewer, roughness) * ks;
    double r = se.Cs.getRed() * d0.getRed() + s0.getRed();
    double g = se.Cs.getGreen() * d0.getGreen() + s0.getGreen();
    double b = se.Cs.getBlue() * d0.getBlue() + s0.getBlue();
    Scar const sc = scarAt(se, f);
    if (sc.mask > 0.0) {
      GMANVector const n1 = se.faceforward(shadingNormal(se, f, sc), se.I, se.Ng);
      GMANColor const c1 = mix(se.Cs, GMANColor(1.0f, 1.0f, 1.0f) * RtFloat(scaralbedo / kd), pale);
      GMANColor const d1 = amb + se.diffuse(n1) * kd;
      GMANColor const s1 = se.specular(n1, toViewer, glintrough) * glintks;
      r += sc.mask * std::max(0.0, c1.getRed() * d1.getRed() + s1.getRed() - r);
      g += sc.mask * std::max(0.0, c1.getGreen() * d1.getGreen() + s1.getGreen() - g);
      b += sc.mask * std::max(0.0, c1.getBlue() * d1.getBlue() + s1.getBlue() - b);
    }
    return GMANColor(RtFloat(se.Os.getRed() * r), RtFloat(se.Os.getGreen() * g), RtFloat(se.Os.getBlue() * b));
  }

  GMANColor computeOi(GMANSurfaceEnv const& se) const override { return se.Os; }

  gman::BSDF bsdf(GMANSurfaceEnv const& se) const override {
    Frame const f = frame(se);
    Scar const sc = scarAt(se, f);
    gman::BSDF closure(shadingNormal(se, f, sc));
    GMANColor const base = mix(se.Cs, GMANColor(1.0f, 1.0f, 1.0f) * RtFloat(scaralbedo / kd), pale * sc.mask) * kd;
    RtFloat const k = RtFloat(ks + (glintks - ks) * sc.mask);
    addPlasticLobes(closure, clampAlbedo(base), clampAlbedo(GMANColor(k, k, k)),
                    RtFloat(roughness + (glintrough - roughness) * sc.mask), eta);
    return closure;
  }

private:
  GMANVector unitN(GMANSurfaceEnv const& se) const {
    GMANVector n(se.N.getX(), se.N.getY(), se.N.getZ());
    return gman::normalized(n).value_or(n);
  }

  Frame frame(GMANSurfaceEnv const& se) const {
    Frame f;
    GMANPoint const w = GMANPoint(se.P) * se.cameraToWorld;
    double const r = std::hypot(double(w.getX()), double(w.getZ()));
    double const span = std::hypot(double(se.s), double(se.t));
    if (r < kMinRadius || span < kMinSpan) return f;
    double const wx = w.getX() / r, wz = w.getZ() / r;
    double const ox = se.s / span, oz = se.t / span;
    f.cosA = wx * ox + wz * oz;
    f.sinA = wx * oz - wz * ox;
    f.p = {r * ox, w.getY(), r * oz};
    GMANVector const nw = se.toWorld(unitN(se));
    f.n = unit(f.toObject({nw.getX(), nw.getY(), nw.getZ()}));
    f.convex = std::max(0.0, span - kSpanFloor);
    f.valid = true;
    return f;
  }

  GMANVector toCamera(GMANSurfaceEnv const& se, Frame const& f, V3 o) const {
    V3 const w = f.toWorld(o);
    auto const& m = se.cameraToWorld;
    return GMANVector(RtFloat(w.x * m[0][0] + w.y * m[0][1] + w.z * m[0][2]),
                      RtFloat(w.x * m[1][0] + w.y * m[1][1] + w.z * m[1][2]),
                      RtFloat(w.x * m[2][0] + w.y * m[2][1] + w.z * m[2][2]));
  }

  double rnd(GMANSurfaceEnv const& se, double i, double j, double k, int salt) const {
    return se.cellnoise(GMANPoint(RtFloat(i + 0.5 + 131.0 * salt), RtFloat(j + 0.5 + 71.0 * salt),
                                  RtFloat(k + 0.5 + 37.0 * salt)));
  }

  double weight(GMANSurfaceEnv const& se, Frame const& f) const {
    V3 const up = unit({front.getRed(), front.getGreen(), front.getBlue()});
    double const facing = (1.0 - frontbias) + frontbias * std::max(0.0, dot(f.n, up));
    V3 const q = f.p * (1.0 / clusterscale) + V3{3.3, 7.1, 1.9};
    double const patch = smooth(0.4, 0.7, se.noise(GMANPoint(RtFloat(q.x), RtFloat(q.y), RtFloat(q.z))));
    return facing * ((1.0 - cluster) + cluster * patch) * smooth(curvelo, curvehi, f.convex);
  }

  Scar scarAt(GMANSurfaceEnv const& se, Frame const& f) const {
    Scar out;
    if (!f.valid || density <= 0.0f) return out;
    double const keep = density * weight(se, f);
    if (keep <= 0.0) return out;
    V3 const p = f.p, n = f.n;
    V3 const up = unit({front.getRed(), front.getGreen(), front.getBlue()});
    double const fi = std::floor(p.x / cell), fj = std::floor(p.y / cell), fk = std::floor(p.z / cell);
    for (int di = -1; di <= 1; ++di)
      for (int dj = -1; dj <= 1; ++dj)
        for (int dk = -1; dk <= 1; ++dk) {
          double const i = fi + di, j = fj + dj, k = fk + dk;
          if (rnd(se, i, j, k, 1) >= keep) continue;
          V3 const v = p - V3{i + rnd(se, i, j, k, 2), j + rnd(se, i, j, k, 3), k + rnd(se, i, j, k, 4)} * cell;
          double const dn = dot(v, n);
          if (std::abs(dn) > 0.35 * cell) continue;
          double const len = std::min(double(lmax), lmin * std::pow(1.0 - rnd(se, i, j, k, 5), -1.0 / alpha));
          double const wid = std::max(double(wmin), len / (aspect * (0.6 + 0.8 * rnd(se, i, j, k, 6))));
          V3 const vt = v - n * dn;
          V3 const g{2.0 * rnd(se, i, j, k, 8) - 1.0, 2.0 * rnd(se, i, j, k, 9) - 1.0, 2.0 * rnd(se, i, j, k, 10) - 1.0};
          V3 const a = unit(g - n * dot(g, n));
          V3 const b = unit(cross(n, a));
          double const x = dot(vt, a) / len;
          if (std::abs(x) >= 1.0) continue;
          double const y = std::abs(dot(vt, b)) / (wid * (1.0 - x * x));
          if (y >= 1.0) continue;
          double const m = 1.0 - smooth(0.4, 1.0, y);
          if (m <= out.mask) continue;
          V3 t = unit(b + a * (0.6 * (2.0 * rnd(se, i, j, k, 11) - 1.0)));
          V3 const lean = up - n * dot(up, n);
          if (dot(t, lean) < 0.0) t = t * -1.0;
          out.mask = m;
          out.tilt = t * (m * (tiltmin + (tiltmax - tiltmin) * rnd(se, i, j, k, 7)));
        }
    return out;
  }

  GMANVector shadingNormal(GMANSurfaceEnv const& se, Frame const& f, Scar const& sc) const {
    GMANVector const n = unitN(se);
    if (dot(sc.tilt, sc.tilt) == 0.0) return n;
    GMANVector b = n + toCamera(se, f, sc.tilt);
    b = gman::normalized(b).value_or(n);
    GMANVector const ng(se.Ng.getX(), se.Ng.getY(), se.Ng.getZ());
    return gman::ensureValidReflection(ng, -se.I, b);
  }

  RtFloat const ka, kd, ks, roughness, eta;
  RtFloat const pale, scaralbedo, glintks, glintrough, tiltmin, tiltmax, cell, density, lmin, lmax, alpha, wmin, aspect;
  GMANColor const front;
  RtFloat const frontbias, clusterscale, cluster, curvelo, curvehi, showweight;
};

} // namespace gmanshader

static GMANLoadableObjectInfo loadableInfo = {
    "Marble scar surface shader",
    "venus",
    "plastic plus bright needle scars on convex stone, placed in the statue's own frame from its st",
};

extern "C" GMAN_EXPORT GMANLoadableObjectInfo* GMANGetLoadableInfo(void) { return &loadableInfo; }
extern "C" GMAN_EXPORT GMANShader* GMANLoadShader(GMANParameterList const& parameters) {
  return new gmanshader::marblescar(parameters);
}
extern "C" GMAN_EXPORT void GMANDestroyShader(GMANShader* shader) { delete shader; }
