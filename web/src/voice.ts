/* Speech in and out with the browser's own APIs. Hidden where unsupported. */

const Recognition: any =
  (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;

export const canListen = Boolean(Recognition);
export const canSpeak = "speechSynthesis" in window;

export function listen(onText: (text: string) => void, onEnd: () => void): () => void {
  const recognition = new Recognition();
  recognition.lang = "en-IN"; // also copes with Hinglish
  recognition.interimResults = true;
  recognition.onresult = (event: any) =>
    onText(Array.from(event.results, (r: any) => r[0].transcript).join(""));
  recognition.onend = onEnd;
  recognition.onerror = onEnd;
  recognition.start();
  return () => recognition.stop();
}

export function speak(text: string): void {
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text.replace(/₹(\d+)/g, "$1 rupees"));
  utterance.lang = "en-IN";
  window.speechSynthesis.speak(utterance);
}
