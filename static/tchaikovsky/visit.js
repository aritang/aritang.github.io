// The homepage has a resident. About and opted-in posts get one chance at a visit.
(() => {
  const base = document.currentScript.src;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const still = () => reduced.matches || navigator.connection?.saveData;
  const random = (a, b) => a + Math.random() * (b - a);
  const url = name => new URL(name + '.png', base);
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const main = document.querySelector('main');
  if (!main) return;

  // Hold each ink drawing for its original number of 60 Hz ticks.
  function sequence(holds, first = 0) {
    const frames = holds.flatMap((ticks, i) => Array(ticks).fill(first + i));
    return {
      ms: frames.length * 1000 / 60,
      at: t => frames[Math.min(Math.floor(t * frames.length), frames.length - 1)],
    };
  }
  const turnCels = sequence([
    22, 5, 4, 4, 4, 4, 4, 4, 4, 4, 3, 3, 3, 3, 3, 4, 4, 5, 10, 5, 4, 4, 4, 3,
    4, 3, 3, 3, 3, 3, 4, 4, 6, 38, 6, 5, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 4, 4,
  ]);
  // Four settling poses precede the stretch, which starts in a loaf.
  const stretchCels = sequence([
    36, 6, 5, 5, 4, 4, 3, 3, 3, 3, 3, 3, 4, 4, 4, 4, 3, 3, 3, 3, 4, 3, 3, 4, 8, 4, 4, 4,
    4, 4, 4, 4, 5, 6, 26, 5, 4, 4, 4, 4, 4, 3, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 6,
  ], 4);

  async function load(name) {
    const image = new Image();
    image.fetchPriority = 'low';
    image.src = url(name);
    await image.decode();
    return image;
  }

  function player(host, css) {
    const canvas = document.createElement('canvas');
    const w = canvas.width = 176, h = canvas.height = 152;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    canvas.style.cssText = 'height:auto;pointer-events:none;z-index:1;' + css;
    canvas.setAttribute('aria-hidden', 'true');
    host.append(canvas);

    // Only the tail swish uses fractional frames.
    ctx.globalCompositeOperation = 'lighter';
    function draw(image, frame) {
      const i = Math.floor(frame), mix = frame - i;
      const n = image.naturalHeight / h;
      ctx.clearRect(0, 0, w, h);
      ctx.globalAlpha = 1 - mix;
      ctx.drawImage(image, 0, i % n * h, w, h, 0, 0, w, h);
      if (!mix) return;
      ctx.globalAlpha = mix;
      ctx.drawImage(image, 0, (i + 1) % n * h, w, h, 0, 0, w, h);
    }
    return { canvas, draw };
  }

  function home(card) {
    const pet = player(card, 'position:absolute;bottom:calc(100% - 5px);left:50%;width:min(88px,22%)');
    if (!pet) return;
    const { canvas, draw } = pet;
    let direction = Math.random() < .5 ? 1 : -1;
    const step = 210; // One stride in the 528-unit card coordinate system.
    let position = 0;
    // Scale from the paw line so the feet stay on the edge of the card.
    canvas.style.transformOrigin = '50% 94%';
    function place(x, size = 1) {
      canvas.style.transform = `translateX(${100 * x / 528 - 50}%) scale(${direction * size}, ${size})`;
    }
    function fit() {
      const footer = main.querySelector('.home-info .entry-footer');
      if (!footer) return;
      const gap = card.getBoundingClientRect().top - footer.getBoundingClientRect().bottom;
      canvas.style.width = `min(22%, ${Math.max(32, Math.min(88, gap * 1.1))}px)`;
    }
    fit();
    new ResizeObserver(fit).observe(main.querySelector('.home-info'));
    function rest() {
      place(position);
      canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
      canvas.style.background = `url("${url('rest')}") center / contain no-repeat`;
    }
    rest();
    if (still()) return;

    let visible = false, resume;
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible && resume) {
        const wake = resume;
        resume = null;
        wake();
      }
    }).observe(canvas);
    const inView = () => visible || new Promise(resolve => { resume = resolve; });

    // No animation clock while sitting still or scrolled off screen.
    function play(sheet, ms, sample) {
      return new Promise(resolve => {
        let elapsed = 0, prev, lastFrame;
        function tick(now) {
          if (still()) return resolve();
          if (!visible) {
            prev = undefined;
            resume = () => requestAnimationFrame(tick);
            return;
          }
          if (prev !== undefined) elapsed += Math.min(64, now - prev);
          prev = now;
          const t = Math.min(1, elapsed / ms);
          const frame = sample(t);
          if (frame !== lastFrame) {
            draw(sheet, frame);
            if (lastFrame === undefined) canvas.style.background = '';
            lastFrame = frame;
          }
          if (t < 1) requestAnimationFrame(tick);
          else resolve();
        }
        requestAnimationFrame(tick);
      });
    }

    // Start and finish on the raised head. Each pair is [tick, distance].
    const gait = [
      [0, 0], [24, 6], [28, 21], [31, 27], [33, 31], [35, 36], [37, 41],
      [39, 46], [41, 54], [43, 61], [45, 68], [47, 76], [50, 82], [53, 89],
      [56, 103], [59, 124], [62, 136], [65, 142], [68, 148], [72, 152], [84, 154],
      [88, 156], [92, 159], [95, 162], [98, 164], [101, 165], [104, 166], [107, 167],
      [110, 170], [113, 172], [116, 174], [119, 178], [125, 179], [129, 179], [133, 179],
      [136, 179], [139, 179], [142, 179], [145, 179], [149, 179], [154, 179],
    ];
    // The first eight drawings depend on the seated pose. Both paths join at 8.
    const rise = sequence([
      4, 3, 3, 3, 3, 3, 3, 3,
      3, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 2, 3, 3,
    ]);
    async function stroll(fromTurn = false) {
      const [sit, walk] = await Promise.all([load('sit'), load('walk')]);
      const steps = Math.floor(random(2, 4)) - direction * position / step;
      const [cycle, stride] = gait.at(-1);
      // Align the planted paw with the seated drawing at the start and end.
      function placeStep(progress) {
        place(position + direction * (step * progress - 69), 1.3);
      }
      await play(sit, rise.ms, t => {
        if (t === 0) placeStep(0);
        const frame = rise.at(t);
        return fromTurn && frame < 8 ? 22 + frame : frame;
      });
      let i = 0;
      await play(walk, steps * cycle * 1000 / 60, t => {
        const time = t * steps * cycle;
        const tick = time % cycle;
        if (tick < gait[i][0]) i = 0;
        while (tick >= gait[i + 1][0]) i++;
        const [start, x] = gait[i], [end, next] = gait[i + 1];
        const distance = x + (next - x) * (tick - start) / (end - start);
        const progress = Math.floor(time / cycle) + distance / stride;
        placeStep(progress);
        return i;
      });
      position += direction * step * steps;
      await sleep(200);
      await play(sit, rise.ms * 1.12, t => rise.at(1 - t));
      rest();
    }

    async function turn() {
      const sheet = await load('turn');
      const facing = direction;
      await play(sheet, turnCels.ms, t => {
        if (t === 0) place(position, 1.11);
        const i = turnCels.at(t);
        // Switch sides in B2, when the back and upright tail are centered.
        if (i >= 18 && direction === facing) {
          direction = -facing;
          place(position, 1.11);
        }
        return i;
      });
    }

    async function stretch() {
      const sheet = await load('stretch');
      await play(sheet, 360, t => Math.floor(4 * t));
      await play(sheet, stretchCels.ms, stretchCels.at);
      if (still()) return;
      draw(sheet, 4);
      await sleep(random(1200, 3200));
      await play(sheet, 420, t => Math.round(4 * (1 - t)));
      rest();
    }

    async function live() {
      await sleep(1250);
      while (!still()) {
        await inView();
        if (still()) break;
        await play(await load('sway'), 3000, t => 60 * t);
        await sleep(random(1600, 4500));
        await inView();
        if (still()) break;
        if (position) await turn();
        if (!still()) await stroll(position !== 0);
        await sleep(random(5000, 13000));
        if (!still() && Math.random() < .45) {
          await inView();
          await stretch();
          await sleep(random(4500, 9500));
        }
      }
    }
    live().then(rest, rest);
  }

  if (main.querySelector(':scope > .home-info')) {
    const card = main.querySelector(':scope > .post-entry');
    if (card) home(card);
    return;
  }

  const cooldown = 'tchaikovsky.nextVisit';
  if (!Element.prototype.animate || still() || Math.random() >= .4) return;
  try {
    if (Number(sessionStorage.getItem(cooldown)) > Date.now()) return;
  } catch { /* Storage is optional. */ }

  function busy() {
    return document.hidden || still() || document.querySelector(
      '.sb:not([data-mode="closed"]), dialog[open], :focus:is(input, textarea, [contenteditable])'
    );
  }

  function placement() {
    if (innerHeight < 420) return;
    // PaperMod's gutter includes the responsive padding inside <main>.
    const gutter = main.getBoundingClientRect().left + parseFloat(getComputedStyle(main).paddingLeft);
    if (gutter < 60) return;
    const right = gutter >= 144 && Math.random() < 0.4;
    const inset = right ? 84 : 4; // Leave the Sleepingbot launcher clear.
    const space = Math.floor(gutter) - inset - 4;
    const width = Math.min(88, space);
    const offset = inset + Math.floor(Math.random() * (space - width));
    const x = right ? innerWidth - offset - width / 2 : offset + width / 2;
    const under = document.elementFromPoint(x, innerHeight - width / 2);
    if (![main, document.body, document.documentElement].includes(under)) return;
    return `position:fixed;bottom:0;width:${width}px;${right ? 'right' : 'left'}:${offset}px;scale:${right ? -1 : 1} 1`;
  }

  async function visit() {
    if (busy()) return;
    const css = placement(), width = innerWidth;
    if (!css) return;
    const name = ['sway', 'turn', 'stretch'][Math.floor(Math.random() * 3)];
    const image = await load(name);
    if (busy() || width !== innerWidth) return;
    const pet = player(document.body, css);
    if (!pet) return;
    const { canvas, draw } = pet;
    try {
      sessionStorage.setItem(cooldown, Date.now() + random(120000, 300000));
    } catch { /* Still just one visit on this page. */ }

    const sample = name === 'sway' ? t => t * 60
      : name === 'turn' ? turnCels.at : stretchCels.at;
    const duration = 4950;
    let lastFrame;
    const slide = canvas.animate([
      { transform: 'translateY(100%)', easing: 'ease-out' },
      { transform: 'translateY(66%)', offset: .08 },
      { transform: 'translateY(66%)', offset: .145, easing: 'ease-in-out' },
      { transform: 'translateY(0)', offset: .25 },
      { transform: 'translateY(0)', offset: .87, easing: 'ease-in-out' },
      { transform: 'translateY(100%)' },
    ], { duration, fill: 'both' });
    function tick() {
      if (slide.playState === 'finished' || busy() || innerWidth !== width) {
        canvas.remove();
        return;
      }
      const t = Math.min(1, Math.max(0, (slide.currentTime - 1250) / 3000));
      const frame = sample(t);
      if (frame !== lastFrame) draw(image, frame);
      lastFrame = frame;
      requestAnimationFrame(tick);
    }
    tick();
  }

  setTimeout(() => visit().catch(() => {}), random(5000, 24000));
})();
