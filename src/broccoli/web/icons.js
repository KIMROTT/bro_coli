/* Phosphor Icons (MIT) 로컬 스프라이트 헬퍼.
 * - 아이콘은 전부 /vendor/phosphor/phosphor-sprite.svg 의 <symbol id="ph-이름"> 을 참조한다.
 * - 사용: phIcon("folder")  →  <svg class="icon" aria-hidden="true"><use href="…#ph-folder"></use></svg>
 * - 색은 CSS(fill: currentColor)가 정하므로 마크업에 색을 넣지 않는다.
 */
(function () {
  "use strict";

  var SPRITE = "/vendor/phosphor/phosphor-sprite.svg";

  window.phIcon = function (name, extraClass) {
    return (
      '<svg class="icon' + (extraClass ? " " + extraClass : "") + '" aria-hidden="true">' +
      '<use href="' + SPRITE + "#ph-" + name + '"></use></svg>'
    );
  };
})();
