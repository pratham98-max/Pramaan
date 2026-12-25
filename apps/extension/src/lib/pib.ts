// PIB Fact Check's public WhatsApp hotline: https://www.pib.gov.in/FAQ_fact.aspx?reg=3&lang=1
const HOTLINE = "https://wa.me/918799711259";
const MAX_CHARS = 600; // a Hindi letter takes nine characters in a link, and servers refuse long ones

/** Opens WhatsApp with the text filled in; the user still has to press Send there. */
export function pibLink(text: string): string {
  // By whole characters, and without broken ones: half an emoji makes encodeURIComponent throw.
  const message = Array.from(text.trim().replace(/\p{Cs}/gu, "")).slice(0, MAX_CHARS).join("");
  return message ? `${HOTLINE}?text=${encodeURIComponent(message)}` : HOTLINE;
}
