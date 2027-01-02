// A picture made on the device, handed to the device's own share sheet, or saved where there is none (DECISIONS.md
// D376, D395). `make` draws it only when it is asked for and answers with a canvas.
import { t } from "./i18n.js";

export const picture = async (make) => {
  const canvas = await make();
  return new Promise((done, not) => canvas.toBlob((blob) => (blob ? done(blob) : not(new Error("no picture"))), "image/png"));
};

export const shares = () => {
  try {
    return Boolean(navigator.canShare && navigator.canShare({ files: [new File([""], "a.png", { type: "image/png" })] }));
  } catch {
    return false;
  }
};

function kept(blob, name = "repetita.png") {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 4000);
  return t("Saved: the picture is among your downloads.");
}
const failed = (error) => (error && error.name === "AbortError" ? "" : t("The picture could not be made. Try again."));

// A file handed over as it is (D422): a phone's share sheet takes it to the app that opens it; a computer keeps it.
export async function give(blob, name) {
  const file = new File([blob], name, { type: blob.type });
  if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file] });
      return "";
    } catch (error) {
      if (error.name === "AbortError") return "";
    }
  }
  kept(blob, name);
  return t("Saved: it is among your downloads.");
}

// What to say of it when it is done: nothing when the share sheet took it, or was closed.
export async function send(make) {
  try {
    const blob = await picture(make);
    if (!shares()) return kept(blob);
    await navigator.share({ files: [new File([blob], "repetita.png", { type: "image/png" })] });
    return "";
  } catch (error) {
    return failed(error);
  }
}
export async function save(make) {
  try {
    return kept(await picture(make));
  } catch (error) {
    return failed(error);
  }
}
