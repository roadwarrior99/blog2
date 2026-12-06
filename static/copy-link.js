// Copy-to-clipboard for any <button data-copy="url">. Shared by the upload and
// TikTok import pages. A sibling <input> is selected as a fallback.
document.querySelectorAll('button[data-copy]').forEach(function (btn) {
  var label = btn.textContent;
  btn.addEventListener('click', function () {
    var url = btn.dataset.copy;
    var input = btn.parentNode.querySelector('input');
    function done() {
      btn.textContent = 'Copied ✓';
      btn.classList.add('done');
      setTimeout(function () { btn.textContent = label; btn.classList.remove('done'); }, 2000);
    }
    function fallback() {
      if (input) { input.select(); document.execCommand('copy'); }
      done();
    }
    // navigator.clipboard needs a secure context; fall back to selecting the field.
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(url).then(done, fallback);
    } else {
      fallback();
    }
  });
});
