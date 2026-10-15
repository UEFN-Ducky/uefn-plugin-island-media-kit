/* Voice-over panel (left rail): lines of text spoken by a Ducky voice or recorded, placed on the
   timeline as audio clips that keep their text. Mixed into the panel component. */
window.IMKVoiceMixin=Base=>class extends Base{
  voPanel(s){return{empty:true}}
  voClip(c,m){return null}
};
