// Reuse the white-background foreground definition at four pixels per point.
// A half-point allowance corresponds to two pixels at this sampling density.
async ({svg, frame, content}) => {
  const image = new Image();
  image.src = 'data:image/svg+xml;base64,' + svg;
  await image.decode();
  const [x, y, x1, y1] = content;
  const width = x1 - x, height = y1 - y;
  const [left, top, right, bottom] = frame;
  const w = Math.ceil(width * 4), h = Math.ceil(height * 4);
  const sheet = document.createElement('canvas');
  sheet.width = w;
  sheet.height = h;
  sheet.getContext('2d').drawImage(image, 0, 0, width * 4, height * 4);
  const {mask} = foreground(sheet, w, h, false);
  let ink = 0, outside = 0;
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    ink++;
    const px = x + ((i % w) + 0.5) / 4;
    const py = y + (Math.floor(i / w) + 0.5) / 4;
    if (px < left - 0.5 || px > right + 0.5 || py < top - 0.5 || py > bottom + 0.5) outside++;
  }
  return {ink, outside};
}
