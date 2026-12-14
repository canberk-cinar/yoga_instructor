/**
 * Adds universal / app links when FORMA_LINK_DOMAIN is set at build time (the web app's host).
 * That host must also serve apple-app-site-association and assetlinks.json.
 */
const PATHS = ["/reset-password", "/verify-email", "/trainers", "/messages", "/consents"];

module.exports = ({ config }) => {
  const host = process.env.FORMA_LINK_DOMAIN;
  if (!host) return config;
  return {
    ...config,
    ios: { ...config.ios, associatedDomains: [`applinks:${host}`] },
    android: {
      ...config.android,
      intentFilters: [
        {
          action: "VIEW",
          autoVerify: true,
          data: PATHS.map((pathPrefix) => ({ scheme: "https", host, pathPrefix })),
          category: ["BROWSABLE", "DEFAULT"],
        },
      ],
    },
  };
};
