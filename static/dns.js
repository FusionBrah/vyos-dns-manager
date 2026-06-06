document.addEventListener("DOMContentLoaded", function () {
  var select = document.getElementById("domain");
  if (select) {
    select.addEventListener("change", function () {
      this.form.submit();
    });
  }

  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      var btn = form.querySelector("button[type='submit']");
      if (!btn || btn.classList.contains("is-loading")) return;

      e.preventDefault();
      btn.classList.add("is-loading");
      var spinner = document.createElement("span");
      spinner.className = "spinner";
      btn.prepend(spinner);

      requestAnimationFrame(function () {
        form.submit();
      });
    });
  });
});
