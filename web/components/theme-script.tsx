/** Inline script to set dark class before paint (avoids flash). */
export function ThemeScript() {
  const script = `(function(){try{var k="rop-theme";var m=localStorage.getItem(k)||"system";var d=m==="dark"||(m==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.classList.toggle("dark",d);}catch(e){}})();`;
  return <script dangerouslySetInnerHTML={{ __html: script }} />;
}