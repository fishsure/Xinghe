window.__ModuleLoader__.load({
  id: '@ai4ai/harness-branding',
  factory: (require) => {
    const { Fragment, jsx, jsxs } = require('react/jsx-runtime');
    const { useCallback, useState } = require('react');
    const { createPortal } = require('react-dom');
    const logo = require.asset('__AI4AI_LOGO_ASSET__');
    function CompactMark({size = 24}) {
      return jsx('span', {'data-ai4ai-brand':'compact', style:{display:'inline-block',width:size,height:size,overflow:'hidden',position:'relative'},
        children:jsx('img',{src:logo,alt:'科研星河',style:{width:size*3.8,height:'auto',maxWidth:'none',position:'absolute',left:-size*0.33,top:'50%',transform:'translateY(-50%)'}})});
    }
    function SidebarName() {
      return jsx('img',{src:logo,alt:'科研星河 · AI4AI','data-ai4ai-brand':'sidebar',style:{display:'block',width:200,maxWidth:'100%',height:'auto'}});
    }
    function ProducerCredit() {
      return jsxs('div', {className:'ai4ai-producer-credit', children:[
        jsxs('p', {className:'ai4ai-producer-institutions', children:[
          jsx('span', {children:'中国科学技术大学'}),
          jsx('span', {'aria-hidden':true, className:'ai4ai-producer-separator', children:'·'}),
          jsx('span', {children:'认知智能全国重点实验室'}),
        ]}),
        jsx('p', {lang:'en', children:'AGI Research Group'}),
      ]});
    }
    function ProducerFooter() {
      return jsxs('footer', {className:'ai4ai-producer-footer', 'aria-label':'出品信息', children:[
        jsxs('div', {className:'ai4ai-producer-layout', children:[
          jsxs('div', {className:'ai4ai-producer-identity', children:[
            jsx('img', {src:logo, alt:'科言星河', width:2172, height:724}),
            jsx('small', {children:'© 2026'}),
          ]}),
          jsx(ProducerCredit, {}),
          jsxs('a', {href:'https://ustcagi.github.io/', target:'_blank', rel:'noopener noreferrer', className:'ai4ai-producer-link', children:[
            '关于我们',
            jsx('svg', {width:16, height:16, 'aria-hidden':true, children:
              jsx('use', {href:'#dsw-icon-chevron-right-outline-regular'}),
            }),
          ]}),
        ]}),
      ]});
    }
    function HeroMark() {
      const [composer, setComposer] = useState(null);
      const setLogoRef = useCallback(node => {
        setComposer(node?.closest('[class$="_composerHero"], [data-composer-seat]') ?? null);
      }, []);
      const host = composer?.closest('[data-conversation-content]');
      return jsxs(Fragment, {children:[
        jsx('img',{ref:setLogoRef,src:logo,alt:'科言星河 · AI4AI','data-ai4ai-brand':'hero',style:{display:'block',width:'min(420px, 72vw)',maxWidth:'100%',height:'auto'}}),
        composer && createPortal(jsx('p',{className:'ai4ai-hero-tagline',children:'模型订单式能力增强开发平台'}), composer),
        host && createPortal(jsx(ProducerFooter, {}), host),
      ]});
    }
    function apply(ctx) {
      ctx.slots.inject('sidebar.brand.mark', () => ctx.slots.inject('sidebar.brand.name', function* () {
        yield ctx.slots.register({name:'sidebar.brand.mark'}, CompactMark);
        yield ctx.slots.register({name:'sidebar.brand.name'}, SidebarName);
      }));
      ctx.slots.inject('conversation.hero.brand.mark', () => ctx.slots.register({name:'conversation.hero.brand.mark'}, HeroMark));
      ctx.effect(() => {
        const style = document.createElement('style');
        style.dataset.ai4aiBrand = 'styles';
        style.textContent = `
          [class$="_panelList"] button[class*="_panelRow"]:has(svg[data-icon="dsw-icon-clock-outline-regular"]),
          [class$="_panelList"] [class*="_moreAnchor"] { display: none; }
          [class$="_brandMark"]:has([data-ai4ai-brand="compact"]) { display: none !important; }
          [class$="_brandName"]:has([data-ai4ai-brand="sidebar"]),
          [class$="_brandIdentity"]:has([data-ai4ai-brand="sidebar"]) { height: auto !important; overflow: visible !important; }
          button:has([data-ai4ai-brand="sidebar"]) { height: 68px !important; overflow: visible !important; }
          [class$="_logoRow"]:has([data-ai4ai-brand="sidebar"]) { height: 80px !important; overflow: visible !important; }
          [class$="_fishHitbox"]:has([data-ai4ai-brand="hero"]) { width: auto !important; height: auto !important; line-height: 0; }
          [class$="_fishHitbox"]:has([data-ai4ai-brand="hero"]) + [class$="_titleGroup"] { display: none !important; }
          .ai4ai-producer-footer {
            container-type: inline-size;
            flex: none;
            padding: 0 clamp(16px, 3vw, 36px) max(12px, env(safe-area-inset-bottom));
            color: var(--dsw-alias-label-secondary);
          }
          .ai4ai-producer-layout {
            display: grid;
            grid-template-columns: minmax(125px, 1fr) minmax(0, 2fr) minmax(125px, 1fr);
            align-items: center;
            gap: 12px;
            padding-top: 12px;
            border-top: 1px solid var(--dsw-alias-border-l3);
          }
          .ai4ai-producer-identity { display: grid; justify-items: start; }
          .ai4ai-producer-identity img {
            display: block;
            width: 136px;
            max-width: 100%;
            height: auto;
          }
          body[data-ds-dark-theme] .ai4ai-producer-identity img { filter: brightness(1.5); }
          .ai4ai-producer-identity small { margin-inline-start: 8px; font-size: 12px; }
          .ai4ai-producer-credit { text-align: center; font-size: 13px; line-height: 1.6; }
          .ai4ai-producer-credit p { margin: 0; }
          .ai4ai-producer-institutions { display: flex; flex-wrap: wrap; justify-content: center; gap: 0 8px; }
          .ai4ai-producer-separator { color: var(--dsw-alias-label-tertiary); }
          .ai4ai-producer-link {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            justify-self: end;
            gap: 5px;
            min-height: 36px;
            padding: 5px 12px;
            border: 1px solid var(--dsw-alias-border-l3);
            border-radius: 999px;
            background: var(--dsw-alias-bg-layer-1);
            color: var(--dsw-alias-label-primary);
            white-space: nowrap;
            box-sizing: border-box;
            text-decoration: none;
            font: inherit;
            cursor: pointer;
          }
          .ai4ai-producer-link:hover { background: var(--dsw-alias-interactive-bg-hover); }
          .ai4ai-hero-tagline {
            margin: 0;
            padding-inline: 16px;
            color: var(--dsw-alias-label-secondary);
            text-align: center;
            font-size: clamp(13px, 2vw, 17px);
            font-weight: 500;
            line-height: 1.5;
          }
          @container (max-width: 525px) {
            .ai4ai-producer-layout { grid-template-columns: minmax(0, 1fr) auto; }
            .ai4ai-producer-layout .ai4ai-producer-credit { grid-column: 1 / -1; grid-row: 2; text-align: start; }
            .ai4ai-producer-layout .ai4ai-producer-institutions { justify-content: start; }
          }
        `;
        document.head.append(style);
        const oldTitle = document.title;
        const brandedTitle = '科研星河 · AI4AI';
        const titleNode = document.querySelector('title');
        function updateTitle() {
          const next = document.title.replace(/DeepSeek Harness/gi, brandedTitle);
          if (next !== document.title) document.title = next;
        }
        document.title = brandedTitle;
        const titleObserver = new MutationObserver(updateTitle);
        if (titleNode) titleObserver.observe(titleNode,{childList:true,characterData:true,subtree:true});
        const icons = [...document.querySelectorAll('link[rel~="icon"], link[rel="apple-touch-icon"]')].map(link=>({link,href:link.getAttribute('href'),type:link.getAttribute('type')}));
        for (const {link} of icons) {link.href=logo;link.type='image/png';}
        return () => {
          style.remove();titleObserver.disconnect();document.title=oldTitle;
          for (const {link,href,type} of icons) {
            if(href===null)link.removeAttribute('href');else link.setAttribute('href',href);
            if(type===null)link.removeAttribute('type');else link.setAttribute('type',type);
          }
        };
      });
    }
    return {inject:['slots'],apply};
  }
});
