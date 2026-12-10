// Fichier séparé (pas de script en ligne) : compatible avec la politique CSP « script-src 'self' ».
window.ui = SwaggerUIBundle({
  url: "/api/openapi.json",
  dom_id: "#swagger-ui",
  syntaxHighlight: false,
  validatorUrl: null,
  deepLinking: true,
});
