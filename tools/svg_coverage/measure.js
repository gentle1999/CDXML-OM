// Capture the same page and regional counts displayed in the comparison gallery.
async ({png, svg, boxes, full, onWhite}) => {
  async function decode(type, data) {
    const image = new Image();
    image.src = 'data:image/' + type + ';base64,' + data;
    await image.decode();
    return image;
  }
  const reference = await decode('png', png);
  const image = await decode('svg+xml', svg);
  const w = reference.naturalWidth, h = reference.naturalHeight;
  const left = foreground(reference, w, h, onWhite ? false : undefined, boxes);
  const right = foreground(image, w, h, left.transparent, boxes);
  function counts({ref, svg, shared, missed, extra, changed}) {
    return {ref, svg, shared, missed, extra, ...(changed === undefined ? {} : {changed})};
  }
  const result = full ? counts(comparePixels(left.mask, right.mask, w)) : null;
  const regions = boxes.map((box, i) => counts(compareRegion(left, right, w, box, i)));
  return {result, regions};
}
