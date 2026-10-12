/* Complete original content-font readiness barrier. */
window.IMKFontsReady=Promise.all(window.IMKFontLoads||[]);
window.IMKFontsReady.catch(()=>{window.IMKFontError='The bundled content fonts could not load.';});
