/**
 * E.V.A Cosmos Engine — Real-time 3D starfield, neural constellation links,
 * macro-to-micro warp transitions, and optional Web Audio ambient pad.
 */
(function () {
  const canvas = document.getElementById("cosmos-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  let width = 0;
  let height = 0;
  let stars = [];
  let warpBoost = 0;
  const mouse = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5 };
  const STAR_COUNT = 160;

  function resize() {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  }

  function createStar(randomZ = true) {
    const palette = [
      "34, 211, 238",   // Bioluminescent cyan
      "168, 85, 247",   // Nebula violet
      "96, 165, 250",   // Stellar blue
      "248, 250, 252",  // Starlight white
    ];
    return {
      x: (Math.random() - 0.5) * width * 1.8,
      y: (Math.random() - 0.5) * height * 1.8,
      z: randomZ ? Math.random() * 1400 + 80 : 1450,
      size: Math.random() * 1.7 + 0.6,
      color: palette[Math.floor(Math.random() * palette.length)],
    };
  }

  function initStars() {
    stars = [];
    for (let i = 0; i < STAR_COUNT; i++) stars.push(createStar(true));
  }

  function tick() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    ctx.clearRect(0, 0, width, height);

    mouse.x += (mouse.tx - mouse.x) * 0.04;
    mouse.y += (mouse.ty - mouse.y) * 0.04;
    warpBoost *= 0.93;

    const cx = width * (0.5 + (mouse.x - 0.5) * 0.14);
    const cy = height * (0.5 + (mouse.y - 0.5) * 0.14);
    const speed = 1.15 + warpBoost * 24;
    const projected = [];

    for (let i = 0; i < stars.length; i++) {
      const s = stars[i];
      s.z -= speed;
      if (s.z <= 20) {
        stars[i] = createStar(false);
        continue;
      }
      const k = 420 / s.z;
      const px = cx + s.x * k;
      const py = cy + s.y * k;
      if (px < -40 || px > width + 40 || py < -40 || py > height + 40) continue;

      const alpha = Math.min(1, (1450 - s.z) / 800) * (isLight ? 0.38 : 0.85);
      const r = Math.max(0.7, s.size * k * 1.6);

      if (warpBoost > 0.25) {
        const prevK = 420 / (s.z + speed * 2.2);
        ctx.strokeStyle = `rgba(${s.color}, ${alpha * 0.6})`;
        ctx.lineWidth = r * 0.9;
        ctx.beginPath();
        ctx.moveTo(cx + s.x * prevK, cy + s.y * prevK);
        ctx.lineTo(px, py);
        ctx.stroke();
      }

      ctx.fillStyle = `rgba(${s.color}, ${alpha})`;
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fill();

      if (s.z < 750) projected.push({ x: px, y: py, color: s.color, alpha });
    }

    // Subtle micro-neural constellation lines between nearby foreground nodes
    for (let i = 0; i < projected.length; i++) {
      for (let j = i + 1; j < projected.length; j++) {
        const dx = projected[i].x - projected[j].x;
        const dy = projected[i].y - projected[j].y;
        const d2 = dx * dx + dy * dy;
        if (d2 < 12500) {
          const lineAlpha = (1 - d2 / 12500) * (isLight ? 0.12 : 0.2);
          ctx.strokeStyle = `rgba(${projected[i].color}, ${lineAlpha})`;
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.moveTo(projected[i].x, projected[i].y);
          ctx.lineTo(projected[j].x, projected[j].y);
          ctx.stroke();
        }
      }
    }

    requestAnimationFrame(tick);
  }

  window.addEventListener("resize", () => {
    resize();
    initStars();
  });
  window.addEventListener("pointermove", (e) => {
    mouse.tx = e.clientX / Math.max(window.innerWidth, 1);
    mouse.ty = e.clientY / Math.max(window.innerHeight, 1);
    document.documentElement.style.setProperty("--cursor-x", `${e.clientX}px`);
    document.documentElement.style.setProperty("--cursor-y", `${e.clientY}px`);

    const card = e.target.closest && e.target.closest(".card, .kpi-card, .two-user-card, .sub-card");
    if (card) {
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
      card.style.setProperty("--my", `${e.clientY - rect.top}px`);
    }
  });

  // Optional Web Audio Cosmic Ambient Pad (muted by default, user-toggled)
  let audioCtx = null;
  let audioActive = false;
  let masterGain = null;

  function toggleAmbientAudio() {
    const btn = document.getElementById("audio-toggle-btn");
    if (!audioActive) {
      const AudioCtor = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtor) return;
      if (!audioCtx) {
        audioCtx = new AudioCtor();
        masterGain = audioCtx.createGain();
        masterGain.gain.value = 0.035;
        masterGain.connect(audioCtx.destination);
        [110, 164.81, 220, 277.18].forEach((freq, idx) => {
          const osc = audioCtx.createOscillator();
          osc.type = idx % 2 === 0 ? "sine" : "triangle";
          osc.frequency.value = freq;
          osc.connect(masterGain);
          osc.start();
        });
      } else if (audioCtx.state === "suspended") {
        audioCtx.resume();
      }
      if (masterGain) masterGain.gain.setTargetAtTime(0.035, audioCtx.currentTime, 0.25);
      audioActive = true;
      if (btn) btn.textContent = "🔊";
    } else {
      if (audioCtx && masterGain) {
        masterGain.gain.setTargetAtTime(0.0001, audioCtx.currentTime, 0.15);
      }
      audioActive = false;
      if (btn) btn.textContent = "🔇";
    }
  }

  function playChime() {
    if (!audioActive || !audioCtx) return;
    const osc = audioCtx.createOscillator();
    const g = audioCtx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(523.25, audioCtx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(783.99, audioCtx.currentTime + 0.14);
    g.gain.setValueAtTime(0.04, audioCtx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.22);
    osc.connect(g);
    g.connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + 0.24);
  }

  resize();
  initStars();
  tick();

  window.evaCosmos = {
    warp(strength = 1.0) {
      warpBoost = Math.min(2.0, warpBoost + strength);
      playChime();
    },
    toggleAudio: toggleAmbientAudio,
  };
})();
