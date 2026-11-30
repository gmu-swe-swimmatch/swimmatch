// SwimMatch — small progressive enhancements. Everything works without JS.
(function () {
  "use strict";

  // Mobile nav toggle
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("primary-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Dismissible flash messages
  document.querySelectorAll(".flash__close").forEach(function (btn) {
    btn.addEventListener("click", function () {
      btn.closest(".flash").remove();
    });
  });

  // Auto-submit filter selects on change
  document.querySelectorAll("form[data-autosubmit] select").forEach(function (select) {
    select.addEventListener("change", function () {
      select.form.submit();
    });
  });
})();

// Confirm destructive form submissions (e.g. deleting a post)
(function () {
  "use strict";
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) event.preventDefault();
    });
  });

  // Filter dropdown (<details>): close on outside click or Escape
  document.querySelectorAll("details[data-filter-menu]").forEach(function (menu) {
    document.addEventListener("click", function (event) {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    });
  });

  // Post form: highlight a row when its event is checked, and focus its time input
  document.querySelectorAll("[data-event-toggle]").forEach(function (box) {
    var row = box.closest(".event-row");
    var time = row && row.querySelector(".event-row__time input");
    box.addEventListener("change", function () {
      row.classList.toggle("is-checked", box.checked);
      if (box.checked && time && !time.value) time.focus();
    });
    if (time) {
      time.addEventListener("input", function () {
        if (time.value && !box.checked) { box.checked = true; row.classList.add("is-checked"); }
      });
    }
  });
})();

// "Ask AI" overlay on a post page: sends the question to the server, which adds the post's details.
(function () {
  "use strict";
  var dialog = document.getElementById("ai-dialog");
  var openBtn = document.querySelector("[data-ai-open]");
  if (!dialog || !openBtn || typeof dialog.showModal !== "function") return;

  var form = dialog.querySelector("[data-ai-form]");
  var input = form.querySelector("textarea");
  var submit = form.querySelector("[data-ai-submit]");
  var count = form.querySelector("[data-ai-count]");
  var errorBox = dialog.querySelector("[data-ai-error]");
  var answerBox = dialog.querySelector("[data-ai-answer]");
  var historyBox = dialog.querySelector("[data-ai-history]");
  var historyList = dialog.querySelector("[data-ai-history-list]");

  function updateCount() { count.textContent = input.value.length + " / 300"; }
  function showError(message) { errorBox.textContent = message; errorBox.hidden = false; }

  openBtn.addEventListener("click", function () { dialog.showModal(); input.focus(); });
  dialog.querySelector("[data-ai-close]").addEventListener("click", function () { dialog.close(); });
  dialog.addEventListener("click", function (event) { if (event.target === dialog) dialog.close(); });
  input.addEventListener("input", updateCount);

  dialog.querySelectorAll("[data-ai-suggestion]").forEach(function (chip) {
    chip.addEventListener("click", function () {
      input.value = chip.textContent.trim();
      updateCount();
      form.requestSubmit();
    });
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var question = input.value.trim();
    if (!question) { showError("Type a question or pick one of the suggestions."); return; }

    // Move the previous answer into the history list before asking again.
    if (!answerBox.hidden) {
      var item = document.createElement("li");
      item.appendChild(answerBox.querySelector("[data-ai-answer-q]").cloneNode(true));
      item.appendChild(answerBox.querySelector("[data-ai-answer-a]").cloneNode(true));
      historyList.insertBefore(item, historyList.firstChild);
      historyBox.hidden = false;
    }
    errorBox.hidden = true;
    answerBox.hidden = false;
    answerBox.querySelector("[data-ai-answer-q]").textContent = question;
    answerBox.querySelector("[data-ai-answer-a]").textContent = "Thinking…";
    submit.disabled = true;

    fetch(dialog.getAttribute("data-ask-url"), {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": dialog.getAttribute("data-csrf") },
      body: JSON.stringify({ question: question })
    })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.");
          return data;
        });
      })
      .then(function (data) {
        answerBox.querySelector("[data-ai-answer-a]").textContent = data.answer;
        input.value = "";
        updateCount();
      })
      .catch(function (error) {
        answerBox.hidden = true;
        showError(error.message);
      })
      .finally(function () { submit.disabled = false; });
  });
})();

// "Help me write this" on the new-message form: asks the AI for a draft and puts it in the message box.
(function () {
  "use strict";
  var box = document.querySelector("[data-ai-draft]");
  if (!box) return;
  var button = box.querySelector("[data-ai-draft-button]");
  var notes = box.querySelector("[data-ai-draft-notes]");
  var status = box.querySelector("[data-ai-draft-status]");
  var message = box.closest("form").querySelector("textarea[name=body]");

  function setStatus(text, isError) {
    status.textContent = text;
    status.hidden = false;
    status.classList.toggle("is-error", Boolean(isError));
  }

  button.addEventListener("click", function () {
    if (message.value.trim() && !window.confirm("Replace what you've written with an AI draft?")) return;
    button.disabled = true;
    setStatus("Writing a draft…", false);
    fetch(box.getAttribute("data-draft-url"), {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": box.getAttribute("data-csrf") },
      body: JSON.stringify({ notes: notes.value })
    })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.");
          return data;
        });
      })
      .then(function (data) {
        message.value = data.draft;
        message.focus();
        setStatus("Draft added. Check it and change anything before you send.", false);
      })
      .catch(function (error) { setStatus(error.message, true); })
      .finally(function () { button.disabled = false; });
  });
})();
