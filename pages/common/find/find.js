document.addEventListener('DOMContentLoaded', () => {
  const root = document.querySelector('.find');
  const tabs = document.querySelectorAll('.find-tab');
  const panels = document.querySelectorAll('.find-panel');

  function showTab(name) {
    tabs.forEach((tab) => {
      const on = tab.dataset.tab === name;
      tab.classList.toggle('is-active', on);
      tab.setAttribute('aria-selected', on);
    });
    panels.forEach((panel) => {
      panel.hidden = panel.dataset.panel !== name;
    });
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => showTab(tab.dataset.tab));
  });
  showTab(root.dataset.tab === 'pw' ? 'pw' : 'id');

  const resetForm = document.getElementById('reset-form');
  if (!resetForm) return;
  const error = document.getElementById('reset-error');
  const sendBtn = document.getElementById('send-code');
  const codeMsg = document.getElementById('code-msg');
  let timer = null;

  function showCodeMsg(text, ok) {
    codeMsg.textContent = text;
    codeMsg.classList.toggle('is-ok', ok);
    codeMsg.classList.toggle('is-error', !ok);
    codeMsg.hidden = false;
  }

  function waitResend(seconds) {
    clearInterval(timer);
    sendBtn.disabled = true;
    let left = seconds;
    sendBtn.textContent = `재전송 ${left}초`;
    timer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(timer);
        sendBtn.disabled = false;
        sendBtn.textContent = '다시 받기';
      } else {
        sendBtn.textContent = `재전송 ${left}초`;
      }
    }, 1000);
  }

  sendBtn.addEventListener('click', () => {
    const id = resetForm.elements.namedItem('user_id').value.trim();
    const email = resetForm.elements.namedItem('email').value.trim();
    if (!id || !email) {
      showCodeMsg('아이디와 이메일을 먼저 입력해 주세요', false);
      return;
    }

    const body = new FormData();
    body.append('_csrf_token', resetForm.elements.namedItem('_csrf_token').value);
    body.append('user_id', id);
    body.append('email', email);

    sendBtn.disabled = true;
    sendBtn.textContent = '보내는 중…';
    fetch(sendBtn.dataset.url, { method: 'POST', body })
      .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
      .then(({ ok, data }) => {
        if (ok) {
          showCodeMsg(data.message, true);
          waitResend(60);
          document.getElementById('reset-code').focus();
        } else {
          showCodeMsg(data.error || '인증번호를 보내지 못했어요', false);
          sendBtn.disabled = false;
          sendBtn.textContent = '인증번호 받기';
        }
      })
      .catch(() => {
        showCodeMsg('연결에 실패했어요. 다시 시도해 주세요', false);
        sendBtn.disabled = false;
        sendBtn.textContent = '인증번호 받기';
      });
  });

  resetForm.addEventListener('submit', (event) => {
    const id = resetForm.elements.namedItem('user_id').value.trim();
    const email = resetForm.elements.namedItem('email').value.trim();
    const code = resetForm.elements.namedItem('code').value.trim();
    const pw = resetForm.elements.namedItem('password').value;
    const pw2 = resetForm.elements.namedItem('password_confirm').value;

    let message = '';
    if (!id || !email || !code || !pw || !pw2) {
      message = '모든 칸을 입력해 주세요';
    } else if (!/^\d{6}$/.test(code)) {
      message = '인증번호 6자리를 입력해 주세요';
    } else if (!/^(?=.*[A-Za-z])(?=.*\d).{8,}$/.test(pw)) {
      message = '비밀번호는 영문, 숫자 포함 8자 이상이어야 해요';
    } else if (pw !== pw2) {
      message = '새 비밀번호가 서로 달라요';
    }

    if (message) {
      event.preventDefault();
      error.textContent = message;
      error.hidden = false;
    }
  });
});
