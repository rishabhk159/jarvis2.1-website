/**
 * script.js — 3D Rotating Particle Globe (Canvas API)
 * J.A.R.V.I.S AI Interface
 */

(function () {
  'use strict';

  const canvas = document.getElementById('particleCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  // ── Settings ──
  const CONFIG = {
    particleCount: 380,
    radius: 180,
    baseColor: [0, 212, 255],
    speed: 0.0008,
    dotSize: 1.4,
    connectionDist: 55,
    connectionOpacity: 0.08,
    active: true,
  };

  let W, H, cx, cy;
  let rotX = 0, rotY = 0;
  let mouseX = 0, mouseY = 0;
  let particles = [];
  let animId;

  // ── Resize ──
  function resize() {
    W = canvas.width  = window.innerWidth;
    H = canvas.height = window.innerHeight;
    cx = W / 2;
    cy = H / 2;
  }

  // ── Particle ──
  function createParticle() {
    // Fibonacci sphere distribution for even spread
    const u = Math.random();
    const v = Math.random();
    const theta = 2 * Math.PI * u;
    const phi   = Math.acos(2 * v - 1);

    return {
      ox: CONFIG.radius * Math.sin(phi) * Math.cos(theta),
      oy: CONFIG.radius * Math.sin(phi) * Math.sin(theta),
      oz: CONFIG.radius * Math.cos(phi),
      size: CONFIG.dotSize * (0.6 + Math.random() * 0.8),
      brightness: 0.5 + Math.random() * 0.5,
    };
  }

  function init() {
    particles = [];
    for (let i = 0; i < CONFIG.particleCount; i++) {
      particles.push(createParticle());
    }
  }

  // ── Project 3D → 2D ──
  function project(x, y, z) {
    // Rotate Y
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    let rx = x * cosY + z * sinY;
    let rz = -x * sinY + z * cosY;
    let ry = y;

    // Rotate X
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);
    const finalY = ry * cosX - rz * sinX;
    const finalZ = ry * sinX + rz * cosX;
    const finalX = rx;

    // Perspective
    const perspective = 700 / (700 + finalZ);

    return {
      sx: cx + finalX * perspective,
      sy: cy + finalY * perspective,
      sz: finalZ,
      scale: perspective,
    };
  }

  // ── Draw ──
  function draw() {
    ctx.clearRect(0, 0, W, H);

    // Project all
    const projected = particles.map(p => {
      const proj = project(p.ox, p.oy, p.oz);
      return { ...p, ...proj };
    });

    // Sort far to near for depth
    projected.sort((a, b) => a.sz - b.sz);

    // Draw connections (sparse, only near particles)
    ctx.lineWidth = 0.5;
    for (let i = 0; i < projected.length; i++) {
      const a = projected[i];
      for (let j = i + 1; j < projected.length; j++) {
        const b = projected[j];
        const dx = a.sx - b.sx;
        const dy = a.sy - b.sy;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < CONFIG.connectionDist) {
          const alpha = CONFIG.connectionOpacity * (1 - dist / CONFIG.connectionDist) * a.brightness * b.brightness;
          ctx.strokeStyle = `rgba(${CONFIG.baseColor.join(',')},${alpha.toFixed(3)})`;
          ctx.beginPath();
          ctx.moveTo(a.sx, a.sy);
          ctx.lineTo(b.sx, b.sy);
          ctx.stroke();
        }
      }
    }

    // Draw particles
    for (const p of projected) {
      const depthFactor = (p.sz + CONFIG.radius) / (2 * CONFIG.radius); // 0 → 1
      const alpha = (0.3 + depthFactor * 0.7) * p.brightness;
      const r = p.size * (0.5 + depthFactor * 0.5) * p.scale;

      // Glow
      const grd = ctx.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, r * 4);
      grd.addColorStop(0,   `rgba(${CONFIG.baseColor.join(',')},${(alpha * 0.6).toFixed(3)})`);
      grd.addColorStop(1,   `rgba(${CONFIG.baseColor.join(',')},0)`);
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, r * 4, 0, Math.PI * 2);
      ctx.fillStyle = grd;
      ctx.fill();

      // Core dot
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, Math.max(0.5, r), 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${CONFIG.baseColor.join(',')},${alpha.toFixed(3)})`;
      ctx.fill();
    }
  }

  // ── Animation loop ──
  function tick() {
    if (!CONFIG.active) return;
    rotY += CONFIG.speed + (mouseX - cx) * 0.000003;
    rotX += CONFIG.speed * 0.3 + (mouseY - cy) * 0.000002;
    draw();
    animId = requestAnimationFrame(tick);
  }

  // ── Mouse tracking ──
  window.addEventListener('mousemove', e => {
    mouseX = e.clientX;
    mouseY = e.clientY;
  });

  window.addEventListener('resize', () => {
    resize();
  });

  // ── Public API ──
  window.ParticleGlobe = {
    start() {
      CONFIG.active = true;
      if (!animId) tick();
    },
    stop() {
      CONFIG.active = false;
      if (animId) { cancelAnimationFrame(animId); animId = null; }
    },
    setColor(r, g, b) {
      CONFIG.baseColor = [r, g, b];
    },
    isActive() { return CONFIG.active; },
  };

  // ── Init ──
  resize();
  init();

})();
