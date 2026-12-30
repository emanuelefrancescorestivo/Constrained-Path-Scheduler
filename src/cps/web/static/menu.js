// D378: a menu of the top bar closes once one of its places is chosen, at a tap elsewhere and with Escape.
const barMenus = () => document.querySelectorAll(".topbar details[open]");
document.addEventListener("click", ({ target }) => barMenus().forEach((menu) => (!menu.contains(target) || target.closest("a")) && (menu.open = false)));
document.addEventListener("keydown", ({ key }) => {
  if (key !== "Escape") return;
  barMenus().forEach((menu) => {
    menu.open = false;
    menu.querySelector("summary").focus();
  });
});
