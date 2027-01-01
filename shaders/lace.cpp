#include <algorithm>
#include <cmath>

#include <gman/gmanbsdf.h>
#include <gman/gmanloadable.h>
#include <gman/gmanshaderparams.h>
#include <gman/gmansurfaceshader.h>

namespace gmanshader {
namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kEdgeChart = 1000.0;
constexpr double kBandChart = 2000.0;
constexpr double kEdgeDepth = 4.5;

double wrap(double x, double period) { return x - period * std::floor(x / period + 0.5); }

struct Knit {
  double cover = 0.0;
  double green = 0.0;
  double round = 1.0;

  void lay(double distance, double width, double tint) {
    double const c = std::clamp((width - distance) / std::min(0.03, width) + 0.5, 0.0, 1.0);
    if (c <= cover) return;
    double const q = std::min(1.0, std::abs(distance) / width);
    *this = {c, tint, 0.75 + 0.25 * std::sqrt(1.0 - q * q)};
  }
};

double almond(double x, double y, double angle, double length, double width) {
  double const p = x * std::cos(angle) + y * std::sin(angle), q = y * std::cos(angle) - x * std::sin(angle);
  double const along = 2.0 * p / length;
  return std::abs(along) < 1.0 ? std::abs(q) - width * (1.0 - along * along) : 9.0;
}

void net(Knit& k, double u, double v, double cell, double thread) {
  double const a0 = (u + v) / cell, b0 = (u - v) / cell;
  double const a = a0 + 0.13 * std::sin(2.0 * kPi * b0), b = b0 + 0.13 * std::sin(2.0 * kPi * a0);
  k.lay(std::abs(wrap(a, 1.0)) * 0.7071 * cell, thread, 0.0);
  k.lay(std::abs(wrap(b, 1.0)) * 0.7071 * cell, thread, 0.0);
}

double stitch(double u, double v, double gauge) {
  return std::abs(wrap(gauge * v + 1.1 * std::abs(wrap(gauge * u, 1.0)), 1.0)) * 0.75 / gauge;
}

void honeycomb(Knit& k, double u, double v, double cell, double thread) {
  constexpr double kTall = 1.7320508075688772;
  double const x = u / cell, y = v / cell;
  double const ax = wrap(x, 1.0), ay = wrap(y, kTall), bx = wrap(x - 0.5, 1.0), by = wrap(y - 0.5 * kTall, kTall);
  bool const first = ax * ax + ay * ay < bx * bx + by * by;
  double const hx = std::abs(first ? ax : bx), hy = std::abs(first ? ay : by);
  k.lay((0.5 - std::max(hx, 0.5 * hx + 0.5 * kTall * hy)) * cell, thread, 0.0);
}

double odd(double n) { return n - 2.0 * std::floor(0.5 * n); }

struct Clearing {
  double radius;
  bool shows(double u, double v) const { return radius <= 0.0 || std::hypot(u, v) > radius; }
};

void leaf(Knit& k, double e, double fill, double thread, double cord, double tint) {
  if (e < 0.0) k.lay(fill, thread, tint);
  k.lay(std::abs(e), cord, tint);
}

void garden(Knit& k, double u, double v, Clearing const& open) {
  double const fill = stitch(u, v, 1.5);
  double const row = std::floor(v / 13.0);
  double const du = wrap(u + 7.5 * odd(row), 15.0), dv = v - 13.0 * row - 6.5;
  double const x = wrap(du + 7.5, 15.0);
  if (open.shows(u - du, v - dv)) {
    double const r = std::hypot(du, dv), f = std::atan2(dv, du);
    double const petal = 1.65 * (1.0 + std::pow(std::abs(std::cos(3.0 * f)), 0.6));
    if (r < petal) k.lay(fill, 0.11, 0.0);
    k.lay(std::abs(r - petal) * 0.8, 0.17, 0.0);
    if (r < 0.84) k = {};
    k.lay(std::abs(r - 1.0), 0.16, 1.0);
  }
  if (!open.shows(u - x, v - dv)) return;
  for (int side = -1; side <= 1; side += 2)
    leaf(k, almond(x, dv - side * 2.1, side * kPi / 4.0, 4.6, 0.95), fill, 0.09, 0.13, 1.0);
}

void dots(Knit& k, double u, double v) {
  double const row = std::floor(v / 3.1 + 0.5);
  k.lay(std::hypot(wrap(u + 1.875 * odd(row), 3.75), v - 3.1 * row), 0.17, 0.0);
}

void gaze(Knit& k, double u, double v, Clearing const& open) {
  constexpr double kWide = 20.0, kHigh = 15.0;
  double const fill = stitch(u, v, 5.0);
  double const row = std::floor(v / kHigh);
  double const x = wrap(u + 0.5 * kWide * odd(row), kWide), y = v - kHigh * row;
  auto const swag = [](double t) { return 3.2 + 0.045 * t * t; };
  double const slope = 0.09 * x;
  if (open.shows(u, v)) k.lay(std::abs(y - swag(x)) / std::sqrt(1.0 + slope * slope), 0.09, 0.45);
  double const near = std::floor(x / 1.25 + 0.5);
  for (double j = near - 1.0; j <= near + 1.0; j += 1.0) {
    double const at = 1.25 * j;
    if (std::abs(at) > 8.6 || !open.shows(u - x + at, v - y + swag(at))) continue;
    double const out = at < 0.0 ? -1.0 : 1.0, size = 1.0 - 0.035 * std::abs(at);
    for (int side = -1; side <= 1; side += 2) {
      double const e = almond(x - at - 0.35 * out, y - swag(at) - side * 0.85 * size, side * out * 1.05, 1.6 * size, 0.36 * size);
      leaf(k, e, fill, 0.045, 0.065, 0.45);
    }
  }
  double const px = wrap(x + 0.5 * kWide, kWide), py = y - 7.4;
  if (open.shows(u - px, v - py)) {
    for (int j = -3; j <= 3; ++j) {
      double const a = 0.5 * kPi + 0.52 * j, far = 1.75 - 0.1 * std::abs(j);
      leaf(k, almond(px - far * std::cos(a), py - far * std::sin(a), a, 2.7, 0.52), fill, 0.05, 0.085, 0.0);
    }
    k.lay(std::hypot(px, py), 0.42, 0.0);
    if (py > 2.5 && py < 6.2) k.lay(std::abs(px - 0.3 * std::sin(1.2 * py)), 0.07, 0.45);
    for (int j = 0; j < 3; ++j)
      for (int side = -1; side <= 1; side += 2)
        k.lay(std::abs(std::hypot(px - side * 0.72, py - 3.7 - 0.95 * j) - 0.34), 0.07, 0.0);
  }
}

void blossom(Knit& k, double x, double y, double size) {
  double const r = std::hypot(x, y) / size, f = std::atan2(y, x);
  double const lobe = std::abs(std::cos(3.5 * f));
  double const rim = (0.80 + 0.20 * std::sqrt(lobe)) * (1.0 + 0.025 * std::cos(42.0 * f));
  if (r > rim + 0.1) return;
  if (r < rim) {
    k = {};
    double const shade = std::clamp((r - 0.30) / (rim - 0.30), 0.0, 1.0);
    honeycomb(k, x, y, 0.30, 0.018);
    k.lay(std::abs(wrap(4.5 * x + 0.25 * std::sin(6.0 * y), 1.0)) / 4.5, 0.012 + 0.085 * shade * shade, 0.0);
    if (r > 0.34) k.lay(lobe * r * size / 3.5, 0.05, 0.0);
  }
  k.lay(std::abs(r - rim) * size, 0.08, 0.0);
  double const heart = 0.30 * (1.0 + 0.12 * std::cos(5.0 * f));
  if (r < heart) k.lay(stitch(x, y, 5.0), 0.085, 0.0);
  k.lay(std::abs(r - heart) * size, 0.07, 0.0);
  if (std::hypot(x, y - 0.06 * size) < 0.13 * size) k = {};
}

void floret(Knit& k, double x, double y) {
  double const r = std::hypot(x, y), rim = 0.62 + 0.28 * std::abs(std::cos(2.5 * std::atan2(y, x)));
  if (r < rim) k.lay(stitch(x, y, 5.0), 0.075, 0.0);
  k.lay(std::abs(r - rim), 0.055, 0.0);
  if (r < 0.2) k = {};
}

double scatter(double seed, double salt) {
  double const wave = std::sin(12.9898 * seed + 78.233 * salt) * 437.585;
  return wave - std::floor(wave);
}

void plume(Knit& k, double x, double y, double angle, double length, double width, double bend, bool window) {
  double const p = x * std::cos(angle) + y * std::sin(angle), q = y * std::cos(angle) - x * std::sin(angle);
  double const t = p / length;
  if (t <= 0.0 || t >= 1.0) return;
  double const half = width * std::pow(4.0 * t * (1.0 - t), 0.7) * (1.15 - 0.3 * t);
  double const off = q - bend * length * t * t;
  double const e = (std::abs(off) - half) / std::sqrt(1.0 + 4.0 * bend * bend * t * t);
  if (e > 0.25) return;
  if (e < 0.0) {
    k = {};
    bool const sheer = window && std::abs(off) < 0.45 * half && t > 0.2 && t < 0.85;
    if (sheer) net(k, x, y, 0.62, 0.035);
    else k.lay(stitch(x, y, 4.5), 0.062, 0.0);
    k.lay(std::abs(std::abs(off) - 0.45 * half), window ? 0.055 : 0.0001, 0.6);
    if (!window) k.lay(std::abs(off), 0.05, 0.6);
  }
  k.lay(std::abs(e), 0.085, 0.0);
}

void chantilly(Knit& k, double u, double v, Clearing const& open) {
  constexpr double kWide = 15.0, kHigh = 9.5;
  double const base = std::floor(v / kHigh);
  for (int pass = 0; pass < 2; ++pass)
    for (double row = base - 1.0; row <= base + 1.0; row += 1.0) {
      double const shifted = u / kWide + 0.5 * odd(row);
      for (double column = std::floor(shifted); column <= std::floor(shifted) + 1.0; column += 1.0) {
        double const seed = column - 8.0 * std::floor(column / 8.0) + 8.0 * (row - 7.0 * std::floor(row / 7.0));
        double const size = 2.5 + 1.9 * scatter(seed, 1.0), spin = 2.0 * kPi * scatter(seed, 2.0);
        double const x = (shifted - column) * kWide - 3.6 * (scatter(seed, 3.0) - 0.5);
        double const y = v - kHigh * (row + 0.5) - 3.0 * (scatter(seed, 4.0) - 0.5);
        if (!open.shows(u - x, v - y)) continue;
        if (pass == 1) {
          blossom(k, x * std::cos(spin) + y * std::sin(spin), y * std::cos(spin) - x * std::sin(spin), size);
          continue;
        }
        double const bend = scatter(seed, 5.0) < 0.5 ? 0.25 : -0.25;
        for (int j = 0; j < 3; ++j)
          plume(k, x, y, spin + 2.1 * j, size + 3.4 - 0.5 * j, 0.72, bend, j == 1);
        double const far = size + 1.5;
        for (int j = 0; j < 2; ++j) floret(k, x - far * std::cos(spin + 1.0 + 2.1 * j), y - far * std::sin(spin + 1.0 + 2.1 * j));
      }
    }
}

void curl(Knit& k, double x, double y, double turn, double start, double reach) {
  constexpr double kGrow = 0.20;
  double const r = std::hypot(x, y), f = turn * std::atan2(y, x) + start;
  if (r < 1e-6 || r > reach) return;
  double const wind = std::floor((std::log(r / 0.3) / kGrow - f) / (2.0 * kPi) + 0.5);
  double const line = 0.3 * std::exp(kGrow * (f + 2.0 * kPi * wind));
  double const half = 0.25 * line * std::sqrt(std::max(0.0, 1.0 - std::pow(line / reach, 6.0)));
  double const e = std::abs(r - line) - half;
  if (half < 0.02) return;
  if (e < 0.0) k.lay(stitch(x, y, 4.5), 0.062, 0.0);
  k.lay(std::abs(e), 0.075, 0.0);
  k.lay(r, 0.3, 0.6);
}

void scroll(Knit& k, double u, double v, Clearing const& open) {
  constexpr double kWide = 15.0, kHigh = 9.0, kScale = 1.25;
  double const base = std::floor(v / kHigh);
  for (double row = base - 1.0; row <= base + 1.0; row += 1.0) {
    double const around = wrap(u + 0.5 * kWide * odd(row), kWide), up = v - kHigh * (row + 0.5);
    if (!open.shows(u - around, v - up)) continue;
    double const turn = odd(row) < 0.5 ? 1.0 : -1.0;
    for (int side = -1; side <= 1; ++side) {
      double const x = turn * (around + side * kWide) / kScale, y = up / kScale;
      if (std::abs(x) > 9.0) continue;
      curl(k, x - 4.1, y + 1.3, turn, 0.6, 2.9);
      curl(k, x + 4.3, y - 1.9, -turn, 2.2, 2.3);
      curl(k, x - 1.9, y - 3.1, turn, 3.6, 1.6);
      plume(k, x + 1.0, y + 3.2, 3.05, 5.6, 0.62, -0.28, false);
      plume(k, x + 1.0, y + 3.2, 2.55, 5.8, 0.70, -0.28, false);
      plume(k, x + 1.0, y + 3.2, 2.00, 5.4, 0.60, -0.24, false);
      plume(k, x + 1.0, y + 3.2, 0.10, 7.4, 0.62, -0.26, false);
      plume(k, x - 3.0, y - 1.4, 0.95, 4.6, 0.62, -0.30, false);
      plume(k, x + 1.0, y + 3.2, 1.10, 7.6, 1.25, 0.14, true);
    }
  }
}

} // namespace

class lace : public GMANSurfaceShader {
public:
  explicit lace(GMANParameterList const& pl)
      : ka(getFloatParam(pl, RI_KA, 0.5f)), kd(getFloatParam(pl, RI_KD, 0.75f)), kt(getFloatParam(pl, "Kt", 0.22f)),
        pattern(getFloatParam(pl, "pattern", 2.0f)), thread(getFloatParam(pl, "thread", 0.022f)),
        mesh(getFloatParam(pl, "mesh", 0.35f)), clear(getFloatParam(pl, "clear", 0.0f)),
        green(getColorParam(pl, "green", GMANColor(0.50f, 0.62f, 0.38f))) {}

  GMANColor computeCi(GMANSurfaceEnv const& se) const override {
    Knit const k = knit(se);
    auto const n = se.faceforward(se.N, se.I, se.Ng);
    return tint(se, k) * se.Os * RtFloat(k.cover) *
           (se.ambient() * ka + (se.diffuse(n) + se.indirectDiffuse()) * kd + se.diffuse(-n) * kt);
  }

  GMANColor computeOi(GMANSurfaceEnv const& se) const override { return se.Os * RtFloat(knit(se).cover); }

  gman::BSDF bsdf(GMANSurfaceEnv const& se) const override {
    GMANColor const c = tint(se, knit(se));
    auto builder = gman::BSDFBuilder(se.N);
    builder.addLambert(clampAlbedo(c * kd));
    builder.addDiffuseTransmission(clampAlbedo(c * kt));
    return builder.build();
  }

  bool definesBSDF() const override { return true; }

private:
  bool bold() const { return pattern < 1.5f || pattern > 3.5f; }

  void ground(Knit& k, double u, double v) const {
    if (bold()) net(k, u, v, mesh, thread);
    else honeycomb(k, u, v, mesh, thread);
  }

  void edging(Knit& k, double u, double v) const {
    if (pattern > 3.5f) {
      double const in = v - 1.1 * (1.0 - std::abs(std::sin(kPi * u / 5.0)));
      if (in < 0.0) return;
      ground(k, u, v);
      if (in < 1.7) k.lay(stitch(u, v, 4.5), 0.062, 0.0);
      k.lay(in, 0.12, 0.0);
      k.lay(std::abs(in - 1.7), 0.08, 0.6);
      double const eye = std::hypot(wrap(u, 1.0), in - 0.9);
      if (eye < 0.27) k = {};
      k.lay(std::abs(eye - 0.3), 0.06, 0.0);
      k.lay(kEdgeDepth - v, 0.10, 0.0);
    } else if (bold()) {
      double const in = v - 2.2 * (1.0 - std::abs(std::sin(kPi * u / 7.5)));
      if (in < 0.0) return;
      ground(k, u, v);
      k.lay(in, 0.22, 1.0);
      if (in < 1.5) k.lay(stitch(u, v, 1.5), 0.12, 0.0);
      k.lay(std::abs(in - 1.6), 0.13, 1.0);
      k.lay(kEdgeDepth - v, 0.16, 0.0);
    } else if (pattern < 2.5f) {
      double const x = wrap(u + 5.0, 10.0);
      double const in = v - 1.5 * (1.0 - std::abs(std::cos(kPi * x / 10.0)));
      if (in < 0.0) return;
      if (in > 0.85) ground(k, u, v);
      else k.lay(std::abs(wrap(u, 0.5)), 0.035, 0.0);
      k.lay(in, 0.14, 0.0);
      k.lay(std::abs(in - 0.85), 0.075, 0.45);
      double const y = v - 2.0, r = std::hypot(x, y), f = std::atan2(y, x);
      if (r < 1.65) k = {};
      if (r < 1.65 && r > 1.15) k.lay(std::abs(wrap(f * 24.0 / (2.0 * kPi), 1.0)) * 0.36, 0.04, 0.0);
      k.lay(std::abs(r - 1.62), 0.10, 0.0);
      k.lay(std::abs(r - 1.18), 0.07, 0.0);
      double const a = wrap(f, 2.0 * kPi / 8.0);
      double const e = almond(r * std::cos(a) - 0.62, r * std::sin(a), 0.0, 0.85, 0.16);
      k.lay(std::abs(e), 0.055, 0.0);
      k.lay(r, 0.2, 0.45);
      double const near = std::floor(std::abs(x) / 0.8 + 0.5);
      for (double j = std::max(3.0, near - 1.0); j <= std::min(6.0, near + 1.0); j += 1.0)
        leaf(k, almond(std::abs(x) - 0.8 * j, v - 3.35, 1.0, 1.25, 0.26), stitch(u, v, 5.0), 0.045, 0.055, 0.45);
    } else {
      double const in = v - 0.7 - 1.3 * (1.0 - std::abs(std::sin(kPi * u / 7.5)));
      if (in < 0.0) {
        if (in > -0.65) k.lay(std::abs(wrap(u + 0.15 * in * std::sin(9.0 * std::floor(4.0 * u + 0.5)), 0.25)), 0.022, 0.0);
        return;
      }
      ground(k, u, v);
      if (in < 0.55) k.lay(stitch(u, v, 5.0), 0.07, 0.0);
      k.lay(in, 0.09, 0.0);
      k.lay(std::abs(in - 0.6), 0.06, 0.6);
      floret(k, wrap(u, 1.875), in - 1.6);
    }
  }

  Knit knit(GMANSurfaceEnv const& se) const {
    double const u = se.s, v = se.t;
    Knit k;
    if (v >= kBandChart - 0.5) {
      k.lay(stitch(u, v - kBandChart, 3.0), 0.10, 0.0);
      k.lay(v - kBandChart, 0.10, 0.0);
      return k;
    }
    if (v >= kEdgeChart - 0.5) {
      edging(k, u, v - kEdgeChart);
      return k;
    }
    ground(k, u, v);
    Clearing const open{clear};
    if (pattern > 3.5f) {
      scroll(k, u, v, open);
    } else if (bold()) {
      garden(k, u, v, open);
    } else if (pattern < 2.5f) {
      dots(k, u, v);
      gaze(k, u, v, open);
    } else {
      chantilly(k, u, v, open);
    }
    return k;
  }

  GMANColor tint(GMANSurfaceEnv const& se, Knit const& k) const {
    return (se.Cs * RtFloat(1.0 - k.green) + green * RtFloat(k.green)) * RtFloat(k.round);
  }

  RtFloat const ka, kd, kt, pattern, thread, mesh, clear;
  GMANColor const green;
};

} // namespace gmanshader

static GMANLoadableObjectInfo loadableInfo = {"Knitted lace surface shader", "venus",
                                              "Cream lace whose threads and holes are cut by opacity."};

extern "C" GMAN_PLUGIN_EXPORT GMANLoadableObjectInfo* GMANGetLoadableInfo(void) { return &loadableInfo; }

extern "C" GMAN_PLUGIN_EXPORT GMANShader* GMANLoadShader(GMANParameterList const& parameters,
                                                         gman::TextureResolver const&) {
  return new gmanshader::lace(parameters);
}

extern "C" GMAN_PLUGIN_EXPORT void GMANDestroyShader(GMANShader* shader) { delete shader; }
