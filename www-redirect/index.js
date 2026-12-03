// www.agentsindex.org -> agentsindex.org, path and query kept.
// Lives in its own Worker so the main Worker can serve static pages straight
// from assets (asset hits do not count toward the Workers daily request limit).
export default {
  fetch(request) {
    const url = new URL(request.url);
    return Response.redirect(`https://agentsindex.org${url.pathname}${url.search}`, 301);
  },
};
