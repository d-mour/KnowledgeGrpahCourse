const SEATS = 10;

export function tableLayout(width, height) {
  const compact = width < 900;
  const seatRadius = compact ? 27 : 39;
  const radius = Math.max(0, Math.min(Math.min(width, height) * .385, width / 2 - seatRadius - 8));
  const centre = {x: width / 2, y: height / 2};
  const point = index => {
    const angle = Math.PI / 2 + index * 2 * Math.PI / (SEATS + 1);
    return {x: centre.x + radius * Math.cos(angle), y: centre.y + radius * Math.sin(angle)};
  };
  return {point, centre, radius, seatRadius, judgeRadius: compact ? 29 : 35};
}

export function placeAt(element, {x, y}) {
  element.style.left = x + 'px';
  element.style.top = y + 'px';
}
