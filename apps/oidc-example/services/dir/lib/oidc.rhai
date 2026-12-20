// OpenID Provider metadata (OIDC Discovery 1.0), the same on both listeners but for where the
// keys are: each listener names its own `jwks_uri`. Token, introspection and revocation are on
// the internal listener only; apps authenticate with their workload token (README.md).
fn metadata(issuer, internal, keys_at) {
  #{
    issuer: issuer,
    authorization_endpoint: `${issuer}/authorize`,
    end_session_endpoint: `${issuer}/logout`,
    jwks_uri: `${keys_at}/jwks`,
    token_endpoint: `${internal}/token`,
    introspection_endpoint: `${internal}/introspect`,
    revocation_endpoint: `${internal}/revoke`,
    response_types_supported: ["code"],
    subject_types_supported: ["public"],
    scopes_supported: ["openid", "email", "profile"],
    code_challenge_methods_supported: ["S256"],
    grant_types_supported: [
      "authorization_code", "refresh_token", "client_credentials",
      "urn:ietf:params:oauth:grant-type:token-exchange",
    ],
    token_endpoint_auth_methods_supported: ["kubernetes_service_account_jwt"],
    id_token_signing_alg_values_supported: ["RS256"],
  }
}
