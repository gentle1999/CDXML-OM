// Compare foreground pixels at the reference resolution. Alpha preserves faint fills.
function foreground(image, w, h, transparent, regions = []) {
  const sheet = document.createElement('canvas');
  sheet.width = w;
  sheet.height = h;
  const ctx = sheet.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(image, 0, 0, w, h);
  if (transparent === undefined) {
    transparent = ctx.getImageData(0, 0, 1, 1).data[3] === 0;
  }
  const mask = new Uint8Array(w * h);
  for (let y = 0; y < h; y += 128) {
    const pixels = ctx.getImageData(0, y, w, Math.min(h - y, 128)).data;
    for (let i = 0, j = y*w; i < pixels.length; i += 4, j++) {
      const alpha = pixels[i+3];
      const ink = transparent ? alpha :
        alpha * (255 - Math.min(pixels[i], pixels[i+1], pixels[i+2])) / 255;
      mask[j] = ink >= 128 ? 1 : 0;
    }
  }
  const crops = regions.map(([x, y, right, bottom]) =>
    ctx.getImageData(x, y, right - x, bottom - y).data);
  sheet.width = sheet.height = 0;
  return { mask, transparent, crops };
}

function nearby(mask, i, width) {
  const x = i % width;
  const start = Math.max(0, i - 2*width);
  const end = Math.min(mask.length-1, i + 2*width);
  for (let row = i - 2*width; row <= end; row += width) {
    if (row < start) continue;
    const right = row + Math.min(2, width - 1 - x);
    for (let j = row - Math.min(x, 2); j <= right; j++) {
      if (mask[j]) return true;
    }
  }
  return false;
}

function comparePixels(left, right, w) {
  const difference = new Uint8Array(left.length);
  let shared = 0, ref = 0, svg = 0, missed = 0, extra = 0;
  for (let i = 0; i < left.length; i++) {
    if (!left[i] && !right[i]) continue;
    ref += left[i];
    svg += right[i];
    if (left[i] && right[i]) {
      shared++;
      difference[i] = 3;
    } else if (left[i]) {
      const match = nearby(right, i, w);
      if (!match) missed++;
      difference[i] = match ? 5 : 1;
    } else {
      const match = nearby(left, i, w);
      if (!match) extra++;
      difference[i] = match ? 6 : 2;
    }
  }
  const exact = 2 * shared / (ref + svg);
  const recall = 1 - missed / ref, precision = 1 - extra / svg;
  const near = !ref || !svg || !(precision + recall) ? 0 :
    2 * recall * precision / (recall + precision);
  return { difference, exact, near, ref, svg, shared, missed, extra };
}

// Match only within the selected rectangle. Ink outside it cannot satisfy a miss.
function compareRegion(left, right, w, [x, y, r, d], index) {
  const width = r - x;
  const size = width * (d - y);
  const a = new Uint8Array(size), b = new Uint8Array(size);
  const source = left.crops[index], drawn = right.crops[index];
  let changed = 0;
  for (let i = 0; i < size; i++) {
    const p = (y + Math.floor(i / width)) * w + x + i % width;
    a[i] = left.mask[p];
    b[i] = right.mask[p];
    if (a[i] && b[i]) {
      const j = 4 * i;
      if ([0, 1, 2].some(c => Math.abs(source[j+c] - drawn[j+c]) > 15)) changed++;
    }
  }
  const {difference, ...result} = comparePixels(a, b, width);
  return {...result, changed};
}

function paintDiff(canvas, result, w, h, tolerant) {
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  const colors = [[], [211,68,31], [0,122,175], [141,153,158]];
  for (let y = 0; y < h; y += 128) {
    const strip = ctx.createImageData(w, Math.min(128, h-y));
    const data = strip.data;
    for (let i = 0, j = y*w; i < data.length; i += 4, j++) {
      const value = result.difference[j];
      if (value === 0) continue;
      const color = colors[tolerant && value > 3 ? 3 : value & 3];
      data[i] = color[0];
      data[i+1] = color[1];
      data[i+2] = color[2];
      data[i+3] = 255;
    }
    ctx.putImageData(strip, 0, y);
  }
}
