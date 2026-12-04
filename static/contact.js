const form = document.querySelector('#contact-form');
const fields = [...form.querySelectorAll('input, select, textarea')];
const formCard = document.querySelector('.form-card');
const formView = document.querySelector('#form-view');
const successView = document.querySelector('#success-view');
const successTitle = document.querySelector('#success-title');
const submitButton = document.querySelector('#submit-button');
const submitLabel = document.querySelector('#submit-label');
const spinner = submitButton.querySelector('.spinner');
const formError = document.querySelector('#form-error');
const count = document.querySelector('#character-count');
const selectors = {
  identity: '请选择你的身份。',
  region: '请选择国家或地区。',
  occupation: '请选择你的职业。',
};
const numberFormat = new Intl.NumberFormat('zh-CN');
let submitting = false;

function guardUnsavedMessage(event) {
  event.preventDefault();
  event.returnValue = true;
}

function syncDraft() {
  const message = form.elements.message;
  count.textContent = `${numberFormat.format(message.value.length)} / ${numberFormat.format(message.maxLength)}`;
  if (fields.some((field) => field.value.trim())) {
    window.addEventListener('beforeunload', guardUnsavedMessage);
  } else {
    window.removeEventListener('beforeunload', guardUnsavedMessage);
  }
}

function validationMessage(field) {
  if (field.name in selectors) return field.value ? '' : selectors[field.name];
  if (field.name === 'email' && (!field.value || !field.validity.valid || !field.value.split('@')[1]?.includes('.'))) {
    return '请输入有效的邮箱地址。';
  }
  if (field.name === 'message' && !field.value.trim()) return '请填写你的留言。';
  return '';
}

function setError(field, error) {
  if (error) field.setAttribute('aria-invalid', 'true');
  else field.removeAttribute('aria-invalid');
  document.getElementById(`${field.id}-error`).textContent = error;
}

function showErrors(errors) {
  for (const field of fields) setError(field, errors[field.name] || '');
  fields.find((field) => errors[field.name])?.focus();
}

function setPending(pending) {
  submitting = pending;
  form.setAttribute('aria-busy', String(pending));
  submitButton.disabled = pending;
  spinner.hidden = !pending;
  submitLabel.textContent = pending ? '正在提交…' : '提交留言';
}

for (const field of fields) {
  field.addEventListener('input', () => {
    syncDraft();
    if (field.hasAttribute('aria-invalid')) setError(field, validationMessage(field));
  });
  field.addEventListener('blur', () => {
    if (field.value || field.hasAttribute('aria-invalid')) setError(field, validationMessage(field));
  });
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (submitting) return;
  formError.textContent = '';
  const errors = Object.fromEntries(fields.map((field) => [field.name, validationMessage(field)]));
  showErrors(errors);
  if (Object.values(errors).some(Boolean)) return;

  const data = Object.fromEntries(new FormData(form));
  setPending(true);
  try {
    const response = await fetch('/api/contact', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (response.status === 422) {
      showErrors((await response.json()).errors);
      return;
    }
    if (response.status !== 201) throw new Error('Could not save message');
    form.reset();
    syncDraft();
    formView.hidden = true;
    successView.hidden = false;
    formCard.setAttribute('aria-labelledby', 'success-title');
    successTitle.focus();
  } catch {
    formError.textContent = '暂时无法提交，你填写的信息仍在表单中。请稍后重试。';
  } finally {
    setPending(false);
  }
});

document.querySelector('#another-message').addEventListener('click', () => {
  successView.hidden = true;
  formView.hidden = false;
  formCard.setAttribute('aria-labelledby', 'form-title');
  fields[0].focus();
});

syncDraft();
submitButton.disabled = false;
