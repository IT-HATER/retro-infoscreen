/* Turns an image or animated GIF into frames of ASCII text (bright = dense characters).
   Used by the screen and by the preview on the settings page. */
(function (global) {
  const RAMP = " .:-=+*#%@";

  async function decode(blob) {
    const frames = [];
    if ("ImageDecoder" in window && blob.type === "image/gif") {
      try {
        const dec = new ImageDecoder({ data: await blob.arrayBuffer(), type: blob.type });
        await dec.tracks.ready;
        const n = Math.min(dec.tracks.selectedTrack.frameCount || 1, 150);
        for (let i = 0; i < n; i++) {
          const { image } = await dec.decode({ frameIndex: i });
          const bmp = await createImageBitmap(image);
          frames.push({ img: bmp, w: bmp.width, h: bmp.height, dur: Math.max(40, (image.duration || 100000) / 1000) });
          image.close();
        }
        if (frames.length) return frames;
      } catch (e) { /* fall back to the first frame */ }
    }
    const bmp = await createImageBitmap(blob);
    return [{ img: bmp, w: bmp.width, h: bmp.height, dur: 1000 }];
  }

  function convert(frames, cols, removeBg) {
    const { w, h } = frames[0];
    const rows = Math.max(4, Math.round(cols * h / w * 0.5));
    const oc = document.createElement("canvas");
    oc.width = cols; oc.height = rows;
    const ctx = oc.getContext("2d", { willReadFrequently: true });
    let bg = null;
    const out = frames.map((f, i) => {
      ctx.clearRect(0, 0, cols, rows);
      ctx.drawImage(f.img, 0, 0, cols, rows);
      const d = ctx.getImageData(0, 0, cols, rows).data;
      if (i === 0) {
        const lum0 = (0.2126 * d[0] + 0.7152 * d[1] + 0.0722 * d[2]) / 255;
        bg = { r: d[0], g: d[1], b: d[2], invert: d[3] > 60 && lum0 > 0.5 };
      }
      const lines = [];
      for (let y = 0; y < rows; y++) {
        let line = "";
        for (let x = 0; x < cols; x++) {
          const k = (y * cols + x) * 4, r = d[k], g = d[k + 1], b = d[k + 2], a = d[k + 3];
          const off = a < 60 || (removeBg && Math.abs(r - bg.r) + Math.abs(g - bg.g) + Math.abs(b - bg.b) < 60);
          let lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
          if (bg.invert) lum = 1 - lum;
          line += off ? " " : RAMP[Math.max(1, Math.min(RAMP.length - 1, Math.round(lum * (RAMP.length - 1))))];
        }
        lines.push(line);
      }
      return { lines, dur: f.dur };
    });
    return { frames: out, cols, rows };
  }

  async function fromBlob(blob, cols, removeBg) {
    const frames = await decode(blob);
    const art = convert(frames, cols, removeBg);
    frames.forEach(f => f.img.close && f.img.close());
    return art;
  }

  global.AsciiArt = { fromBlob, RAMP };
})(window);
