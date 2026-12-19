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
        scarcolor(getColorParam(pl, "scarcolor", GMANColor(1.0f, 1.0f, 0.99f))),
        scarkd(getFloatParam(pl, "scarkd", 0.95f)), scarks(getFloatParam(pl, "scarks", 0.03f)),
        scarrough(getFloatParam(pl, "scarrough", 0.5f)), depth(getFloatParam(pl, "depth", 0.08f)),
        wobble(getFloatParam(pl, "wobble", 0.35f)), cell(getFloatParam(pl, "cell", 0.3f)),
        density(getFloatParam(pl, "density", 1.8f)), rmin(getFloatParam(pl, "rmin", 0.009f)),
        rmax(getFloatParam(pl, "rmax", 0.03f)), alpha(getFloatParam(pl, "alpha", 3.0f)),
        elong(getFloatParam(pl, "elong", 1.5f)),
        front(getColorParam(pl, "front", GMANColor(0.0f, 1.0f, -0.25f))),
        frontbias(getFloatParam(pl, "frontbias", 0.95f)), clusterscale(getFloatParam(pl, "clusterscale", 0.8f)),
        cluster(getFloatParam(pl, "cluster", 0.85f)), curvelo(getFloatParam(pl, "curvelo", 0.3f)),
        curvehi(getFloatParam(pl, "curvehi", 0.55f)), showweight(getFloatParam(pl, "showweight", 0.0f)) {}

  GMANColor computeCi(GMANSurfaceEnv const& se) const override {
    Frame const f = frame(se);
    if (showweight != 0.0f) {
      RtFloat const w = f.valid ? RtFloat(weight(se, f)) : RtFloat(0);
      return GMANColor(w, w, w);
    }
    Scar const sc = scarAt(se, f);
    GMANVector const n = shadingNormal(se, f, sc);
    GMANVector const nf = se.faceforward(n, se.I, se.Ng);
    GMANVector toViewer(-se.I.getX(), -se.I.getY(), -se.I.getZ());
    toViewer = gman::normalized(toViewer).value_or(toViewer);
    GMANColor const base = mix(se.Cs, scarcolor * RtFloat(scarkd / kd), sc.mask);
    GMANColor const d = se.ambient() * ka + (se.diffuse(nf) + se.indirectDiffuse()) * kd;
    GMANColor const s = se.specular(nf, toViewer, RtFloat(roughness + (scarrough - roughness) * sc.mask)) *
                        RtFloat(ks + (scarks - ks) * sc.mask);
    return GMANColor(se.Os.getRed() * (base.getRed() * d.getRed() + s.getRed()),
                     se.Os.getGreen() * (base.getGreen() * d.getGreen() + s.getGreen()),
                     se.Os.getBlue() * (base.getBlue() * d.getBlue() + s.getBlue()));
  }

  GMANColor computeOi(GMANSurfaceEnv const& se) const override { return se.Os; }

  gman::BSDF bsdf(GMANSurfaceEnv const& se) const override {
    Frame const f = frame(se);
    Scar const sc = scarAt(se, f);
    gman::BSDF closure(shadingNormal(se, f, sc));
    GMANColor const base = mix(se.Cs, scarcolor * RtFloat(scarkd / kd), sc.mask) * kd;
    RtFloat const k = RtFloat(ks + (scarks - ks) * sc.mask);
    addPlasticLobes(closure, clampAlbedo(base), clampAlbedo(GMANColor(k, k, k)),
                    RtFloat(roughness + (scarrough - roughness) * sc.mask), eta);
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
    double const facing = (1.0 - frontbias) +
                          frontbias * std::max(0.0, dot(f.n, unit({front.getRed(), front.getGreen(), front.getBlue()})));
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
    double const fi = std::floor(p.x / cell), fj = std::floor(p.y / cell), fk = std::floor(p.z / cell);
    for (int di = -1; di <= 1; ++di)
      for (int dj = -1; dj <= 1; ++dj)
        for (int dk = -1; dk <= 1; ++dk) {
          double const i = fi + di, j = fj + dj, k = fk + dk;
          if (rnd(se, i, j, k, 1) >= keep) continue;
          V3 const v = p - V3{i + rnd(se, i, j, k, 2), j + rnd(se, i, j, k, 3), k + rnd(se, i, j, k, 4)} * cell;
          double const dn = dot(v, n);
          if (std::abs(dn) > 0.5 * cell) continue;
          double const r = std::min(double(rmax), rmin * std::pow(1.0 - rnd(se, i, j, k, 5), -1.0 / alpha));
          V3 const vt = v - n * dn;
          V3 const g{2.0 * rnd(se, i, j, k, 8) - 1.0, 2.0 * rnd(se, i, j, k, 9) - 1.0, 2.0 * rnd(se, i, j, k, 10) - 1.0};
          V3 const a = unit(g - n * dot(g, n));
          V3 const b = unit(cross(n, a));
          double const size = rmax > rmin ? std::clamp((r - rmin) / (rmax - rmin), 0.0, 1.0) : 0.0;
          double const ra = r * (1.0 + elong * std::sqrt(size) * (0.5 + 0.5 * rnd(se, i, j, k, 11)));
          double const x = dot(vt, a) / ra, y = dot(vt, b) / r;
          double const d = std::sqrt(x * x + y * y);
          if (d >= 1.0 + wobble) continue;
          V3 const q = p * (1.5 / r) + V3{rnd(se, i, j, k, 6) * 50.0, rnd(se, i, j, k, 7) * 50.0, 0.0};
          double const edge =
              1.0 + wobble * (2.0 * se.noise(GMANPoint(RtFloat(q.x), RtFloat(q.y), RtFloat(q.z))) - 1.0);
          double const u = d / edge;
          if (u >= 1.0) continue;
          out.mask = std::max(out.mask, 1.0 - smooth(0.55, 1.0, u));
          out.tilt = out.tilt - unit(a * (x / ra) + b * (y / r)) * (4.0 * depth * u * (1.0 - u * u));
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
  GMANColor const scarcolor;
  RtFloat const scarkd, scarks, scarrough, depth, wobble, cell, density, rmin, rmax, alpha, elong;
  GMANColor const front;
  RtFloat const frontbias, clusterscale, cluster, curvelo, curvehi, showweight;
};

} // namespace gmanshader

static GMANLoadableObjectInfo loadableInfo = {
    "Marble scar surface shader",
    "venus",
    "plastic with sparse white, matte scars on convex stone, placed in the statue's own frame from its st",
};

extern "C" GMAN_EXPORT GMANLoadableObjectInfo* GMANGetLoadableInfo(void) { return &loadableInfo; }
extern "C" GMAN_EXPORT GMANShader* GMANLoadShader(GMANParameterList const& parameters) {
  return new gmanshader::marblescar(parameters);
}
extern "C" GMAN_EXPORT void GMANDestroyShader(GMANShader* shader) { delete shader; }
