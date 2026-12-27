// MK Times: the phone menu, today's date and the share button.
{
  const mast = document.querySelector('.mast');
  const burger = document.querySelector('.burger');
  const menu = open => {
    mast.classList.toggle('open', open);
    burger.setAttribute('aria-expanded', open);
    burger.setAttribute('aria-label', open ? 'Close menu' : 'Menu');
  };
  burger.addEventListener('click', () => menu(!mast.classList.contains('open')));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && mast.classList.contains('open')) { menu(false); burger.focus(); } });
  document.addEventListener('click', e => { if (!mast.contains(e.target)) menu(false); });

  const now = new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/London' });
  document.querySelectorAll('.today').forEach(t => { t.textContent = now.replace(',', ''); });

  // Phones open their own share sheet; elsewhere the link is copied
  document.querySelectorAll('[data-share]').forEach(b => b.addEventListener('click', async () => {
    const link = location.href.split(/[?#]/)[0];
    const words = b.querySelector('span');
    try {
      if (navigator.share && matchMedia('(pointer: coarse)').matches) await navigator.share({ title: document.querySelector('h1').textContent, url: link });
      else { await navigator.clipboard.writeText(link); words.textContent = 'Link copied'; }
    } catch (err) { if (err.name !== 'AbortError') words.textContent = 'Couldn’t share'; }
  }));
}
