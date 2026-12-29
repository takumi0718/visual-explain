/* Pure core of the motion of figures for visual-explain.
   This file is the source of truth; assets/skeleton.html embeds it verbatim
   between the FIXED FIGURE MOTION CORE markers (byte-equality is enforced
   by test_skeleton_audit.py). No DOM, no timers, no I/O here. */
(function (global) {
  "use strict";

  const LONGEST_STEP = 420;
  const LONGEST_PLAY = 4500;

  function lineId(from, to) {
    // The name the build gives a line; two boxes never share more than one.
    return from + "→" + to;
  }

  function wayLines(way) {
    return way.slice(1).map(function (box, index) { return lineId(way[index], box); });
  }

  function joinPoints(polylines, tip) {
    // The stem, the line's own part and the arrow tip, each corner once.
    const joined = [];
    polylines.concat(tip ? [[tip]] : []).forEach(function (points) {
      points.forEach(function (point) {
        const last = joined[joined.length - 1];
        if (!last || last[0] !== point[0] || last[1] !== point[1]) joined.push(point);
      });
    });
    return joined;
  }

  function routeSegments(paths) {
    // "travel" is false for the hop from one line to the next, inside a box.
    const segments = [];
    paths.forEach(function (points, index) {
      if (index) segments.push({ from: paths[index - 1][paths[index - 1].length - 1], to: points[0], travel: false });
      points.slice(1).forEach(function (point, at) {
        segments.push({ from: points[at], to: point, travel: true });
      });
    });
    return segments;
  }

  function stepDelay(count) {
    return Math.min(LONGEST_STEP, LONGEST_PLAY / count);
  }

  function scrollLeftFor(x, scale, frameWidth, contentWidth) {
    const furthest = Math.max(0, contentWidth - frameWidth);
    return Math.max(0, Math.min(furthest, x * scale - frameWidth / 2));
  }

  function slideGroups(kinds) {
    // The numbered list belongs to the overview figure right before it.
    const groups = [];
    kinds.forEach(function (kind, index) {
      if (kind === "overview-nav" && groups.length) groups[groups.length - 1].push(index);
      else groups.push([index]);
    });
    return groups;
  }

  function showWidth(frameWidth, room, width, height) {
    // As wide as the frame and the height left allow, within 0.8 to 1.5 times.
    return Math.max(width * 0.8, Math.min(frameWidth, room * width / height, width * 1.5));
  }

  function slideAt(tops, viewHeight, scrolled, atEnd) {
    // The screen of the section being read: the last one that starts above the reader's eyes.
    if (scrolled < 40) return 0;
    if (atEnd) return tops.length - 1;
    return Math.max(0, tops.filter(function (top) { return top < viewHeight * 0.4; }).length - 1);
  }

  const motion = {
    lineId, wayLines, joinPoints, routeSegments, stepDelay, scrollLeftFor, slideGroups, showWidth, slideAt,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = motion;
  else global.VEFigureMotion = motion;
})(globalThis);
