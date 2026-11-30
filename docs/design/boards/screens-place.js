/* The chosen place, Stay and Days screens: a board frame is short, so a screen can open at the part that matters.
   data-scroll-to on the body names an element id; the canvas scrolls to it, under the section index.
   data-scroll-to-phone names another one for a phone, where the canvas is narrower and its sections are taller.
   screen.js sets up the tabs and the section index. */
(function () {
  function go() {
    var phone = window.matchMedia("(max-width: 79.99rem)").matches;
    var id = (phone && document.body.getAttribute("data-scroll-to-phone")) || document.body.getAttribute("data-scroll-to");
    var canvas = document.querySelector(".canvas");
    var target = id && document.getElementById(id);
    if (target && target.closest(".widget") && !document.body.hasAttribute("data-scroll-exact")) { target = target.closest(".widget"); }
    if (!canvas || !target || !canvas.offsetParent) { return; }
    var index = canvas.querySelector(".section-index");
    var offset = index ? index.offsetHeight : 0;
    canvas.scrollTo({ top: canvas.scrollTop + target.getBoundingClientRect().top - canvas.getBoundingClientRect().top - offset - (parseFloat(getComputedStyle(target).scrollMarginTop) || 0), behavior: "instant" });
  }
  // The cheapest-day strip opens with the traveller's date in view (the cells scroll sideways inside the card).
  function showChosenDate() {
    // Centre the cells that matter (the traveller's date, "Lowest" and "Not known") when they fit; else the date alone.
    var scrollers = document.querySelectorAll(".fare-strip__scroll");
    for (var i = 0; i < scrollers.length; i++) {
      var scroller = scrollers[i];
      var keys = scroller.querySelectorAll(".fare-strip__cell--chosen, .fare-strip__cell--lowest, .fare-strip__cell--unknown");
      if (!keys.length) { continue; }
      var left = Infinity, right = 0;
      for (var k = 0; k < keys.length; k++) {
        left = Math.min(left, keys[k].offsetLeft);
        right = Math.max(right, keys[k].offsetLeft + keys[k].offsetWidth);
      }
      if (right - left > scroller.clientWidth) {
        var chosen = scroller.querySelector(".fare-strip__cell--chosen") || keys[0];
        left = chosen.offsetLeft; right = left + chosen.offsetWidth;
      }
      scroller.scrollLeft = left - (scroller.clientWidth - (right - left)) / 2;
    }
  }
  window.addEventListener("load", function () {
    showChosenDate();
    go();
    var tab = document.getElementById("tab-trip");
    if (tab) { tab.addEventListener("click", function () { setTimeout(function () { showChosenDate(); go(); }, 0); }); }
  });
})();
