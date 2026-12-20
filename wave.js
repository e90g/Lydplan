// A woven set of sound waves. Draw once at the actual device resolution.
const canvas = document.querySelector('#wave');
new ResizeObserver(() => {
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (!w || !h) return;
  const scale = Math.min(3, window.devicePixelRatio || 1);
  canvas.width = w * scale;
  canvas.height = h * scale;
  const c = canvas.getContext('2d');
  c.scale(scale, scale);
  let seed = 123;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 510; i++) {
    const r = rand() * 0.95;
    c.fillStyle = 'rgba(203,209,255,' + rand() * 0.5 + ')';
    c.beginPath();
    c.arc(w * rand(), h * rand(), r, 0, 2 * Math.PI);
    c.fill();
  }
  const ink = c.createLinearGradient(0, 0, w, 0);
  ['#3f46ed', '#7060ff', '#aa76ff', '#d37dff', '#8967ff', '#4778ff', '#699fff'].forEach((color, i) =>
    ink.addColorStop(i / 6, color),
  );
  c.strokeStyle = ink;
  c.globalCompositeOperation = 'lighter';
  for (let layer = 0; layer < 2; layer++) {
    for (let n = 0; n < 65; n++) {
      const t = n / 64;
      c.beginPath();
      c.globalAlpha = (layer ? 0.11 : 0.23) + 0.31 * Math.pow(t, 3);
      c.lineWidth = layer ? 0.55 : 0.85;
      for (let i = 0; i <= 540; i++) {
        const x = i / 540;
        const amp = Math.exp(-Math.pow((x - 0.51) * 3.45, 2));
        const phase = (layer ? 1.9 : 0) + (x - 0.28) * 15.8 + t * 2.6;
        const y =
          0.57 -
          0.11 * x +
          (t - 0.5) * 0.12 +
          (0.064 + amp * (0.12 + 0.22 * t)) * Math.sin(phase) +
          0.088 * Math.sin(7.3 * x - 4 * t + layer) +
          0.035 * Math.cos(25 * x + t);
        c.lineTo(x * w, h * y);
      }
      c.stroke();
    }
  }
}).observe(canvas);
