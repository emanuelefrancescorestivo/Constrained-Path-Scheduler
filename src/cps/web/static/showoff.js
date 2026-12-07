// D221: a share card made into a picture on the device. The card is the server's own SVG (the
// page's Content-Security-Policy allows images from here only), drawn on a canvas as a PNG of
// 1080 by 1920, then handed to the device's share sheet with the picture, or saved when there
// is none. Layout only: what a card says comes from the server. Without this script, the page's
// links open each card as its image.
import { t } from "./i18n.js";

for (const button of document.querySelectorAll("[data-show-src]")) {
  const status = button.closest("figcaption").querySelector("[data-show-status]");
  button.hidden = false;
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const picture = new Image();
      picture.src = button.dataset.showSrc;
      await picture.decode();
      const canvas = document.createElement("canvas");
      canvas.width = 1080;
      canvas.height = 1920;
      canvas.getContext("2d").drawImage(picture, 0, 0, 1080, 1920);
      const blob = await new Promise((done) => canvas.toBlob(done, "image/png"));
      const file = new File([blob], button.dataset.showName, { type: "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file] });
      } else {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = button.dataset.showName;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(link.href), 4000);
      }
      if (status) status.textContent = "";
    } catch (error) {
      if (error && error.name === "AbortError") return; // the share sheet was closed
      if (status) status.textContent = t("The picture could not be made: open the image instead.");
    } finally {
      button.disabled = false;
    }
  });
}
