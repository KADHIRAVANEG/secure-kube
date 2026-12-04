/* Progressive enhancement: all layer descriptions remain readable without JS. */
(() => {
  function initialize() {
    document.querySelectorAll('[data-layer-explorer]').forEach((explorer) => {
      if (explorer.dataset.ready) return;
      explorer.dataset.ready = 'true';
      const list = explorer.querySelector('[role="tablist"]');
      const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
      const panels = tabs.map((tab) => document.getElementById(tab.getAttribute('aria-controls')));
      const select = (index, focus = false) => {
        tabs.forEach((tab, i) => {
          tab.setAttribute('aria-selected', String(i === index));
          tab.tabIndex = i === index ? 0 : -1;
          panels[i].hidden = i !== index;
          panels[i].setAttribute('role', 'tabpanel');
          panels[i].tabIndex = 0;
        });
        if (focus) tabs[index].focus();
      };
      list.hidden = false;
      explorer.classList.add('sk-enhanced');
      tabs.forEach((tab, index) => {
        tab.addEventListener('click', () => select(index));
        tab.addEventListener('keydown', (event) => {
          let next;
          if (['ArrowDown', 'ArrowRight'].includes(event.key)) next = (index + 1) % tabs.length;
          if (['ArrowUp', 'ArrowLeft'].includes(event.key)) next = (index + tabs.length - 1) % tabs.length;
          if (event.key === 'Home') next = 0;
          if (event.key === 'End') next = tabs.length - 1;
          if (next !== undefined) {
            event.preventDefault();
            select(next, true);
          }
        });
      });
      select(0);
    });
    document.querySelectorAll('[data-copy-target]').forEach((button) => {
      if (button.dataset.ready) return;
      button.dataset.ready = 'true';
      button.hidden = false;
      button.addEventListener('click', async () => {
        const code = document.getElementById(button.dataset.copyTarget);
        const status = button.parentElement.querySelector('[aria-live]');
        try {
          await navigator.clipboard.writeText(code.textContent);
          button.textContent = 'Copied';
          status.textContent = 'Setup commands copied to clipboard.';
        } catch {
          const range = document.createRange();
          range.selectNodeContents(code);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          button.textContent = 'Commands selected';
          status.textContent = 'Clipboard unavailable. Commands selected for manual copying.';
        }
      });
    });
  }
  if (typeof document$ !== 'undefined') document$.subscribe(initialize);
  else if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize);
  else initialize();
})();
