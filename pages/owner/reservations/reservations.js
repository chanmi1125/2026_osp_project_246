document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('pickup-code-form');
  if (!form) return;

  const root = form.closest('.reservations');
  const cards = Array.from(root.querySelectorAll('.reservation-card'));
  const filters = Array.from(root.querySelectorAll('[data-filter]'));
  const menuCount = document.querySelector('[data-owner-waiting-count]');
  const digits = Array.from(form.querySelectorAll('.pickup-digits input'));
  const feedback = document.getElementById('pickup-feedback');
  const selection = document.getElementById('pickup-selection');
  const clearSelection = document.getElementById('clear-pickup-selection');
  const dialog = document.getElementById('pickup-dialog');
  const dialogError = document.getElementById('pickup-dialog-error');
  const submit = form.querySelector('button[type="submit"]');

  let filter = 'all';
  let selected = null;
  let pending = null;

  function message(text, error = false) {
    feedback.textContent = text;
    feedback.classList.toggle('is-error', error);
  }

  function render() {
    const counts = {waiting: 0, completed: 0, cancelled: 0};

    cards.forEach(card => {
      counts[card.dataset.status]++;
      card.hidden = filter !== 'all' && card.dataset.status !== filter;
    });

    root.querySelectorAll('[data-count]').forEach(node => {
      node.textContent = counts[node.dataset.count];
    });

    if (menuCount) menuCount.textContent = counts.waiting;
    filters.forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.filter === filter));
    });

    document.getElementById('reservation-empty').hidden = cards.some(card => !card.hidden);
  }

  function select(card) {
    selected = card;
    selection.textContent = card
      ? '선택한 예약 ' + card.querySelector('.reservation-number').textContent
      : '';
    selection.hidden = !card;
    clearSelection.hidden = !card;
  }

  async function pickup(action, id, code) {
    const data = new FormData(form);
    data.set('action', action);
    data.set('code', code);
    data.set('reservation_id', id);
    submit.disabled = true;

    try {
      const response = await fetch(form.action, {method: 'POST', body: data});
      const result = await response.json();

      if (!response.ok) {
        message(result.message, true);
        return null;
      }

      return result;
    } catch {
      message('요청 결과를 확인할 수 없습니다. 다시 시도해 주세요.', true);
      return null;
    } finally {
      submit.disabled = false;
    }
  }

  digits.forEach((input, index) => {
    input.addEventListener('input', () => {
      input.value = input.value.replace(/[^0-9]/g, '').slice(0, 1);
      message('');
      if (input.value) digits[index + 1]?.focus();
    });

    input.addEventListener('focus', () => input.select());

    input.addEventListener('keydown', event => {
      if (event.key === 'Backspace' && !input.value) {
        digits[index - 1]?.focus();
      }

      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault();
        digits[index + (event.key === 'ArrowLeft' ? -1 : 1)]?.focus();
      }
    });

    input.addEventListener('paste', event => {
      event.preventDefault();
      const pasted = (event.clipboardData?.getData('text') ?? '').trim();
      if (!/^[0-9]{1,4}$/.test(pasted)) return;

      const start = pasted.length === digits.length ? 0 : index;
      const values = pasted.slice(0, digits.length - start);

      [...values].forEach((value, offset) => {
        digits[start + offset].value = value;
      });

      digits[Math.min(start + values.length, digits.length - 1)].focus();
      message('');
    });
  });

  filters.forEach(button => button.addEventListener('click', () => {
    filter = button.dataset.filter;
    render();
  }));

  clearSelection.addEventListener('click', () => {
    select(null);
    message('');
    digits[0].focus();
  });

  root.addEventListener('click', event => {
    const button = event.target.closest('.complete-pickup');
    if (!button || submit.disabled) return;

    select(button.closest('.reservation-card'));
    message('');
    digits[0].focus();
    digits[0].select();
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submit.disabled) return;

    const code = digits.map(input => input.value).join('');
    message('');
    const result = await pickup('verify', selected?.dataset.id ?? '', code);
    if (!result) return;

    const card = cards.find(item => item.dataset.id === result.id);
    if (!card || card.dataset.status !== 'waiting') {
      message('예약 목록이 변경되었습니다. 새로고침해 주세요.', true);
      return;
    }

    pending = {card, code};
    const details = ['.reservation-number', 'h2', '.reservation-buyer', 'strong'];
    document.getElementById('pickup-dialog-description').textContent =
      details.map(selector => card.querySelector(selector).textContent).join(' · ');

    dialogError.hidden = true;
    dialog.returnValue = '';
    dialog.showModal();
  });

  dialog.addEventListener('close', async () => {
    const verified = pending;
    pending = null;
    if (!verified || dialog.returnValue !== 'complete') return;

    const {card, code} = verified;
    const result = await pickup('complete', card.dataset.id, code);

    if (!result) {
      pending = verified;
      dialogError.textContent = feedback.textContent;
      dialogError.hidden = false;
      dialog.returnValue = '';
      dialog.showModal();
      return;
    }

    card.dataset.status = result.status;
    card.querySelector('.reservation-state').textContent = '픽업 완료';
    card.querySelector('.complete-pickup')?.remove();
    digits.forEach(input => { input.value = ''; });
    select(null);
    message(result.message);
    render();
    digits[0].focus();
  });

  render();
});