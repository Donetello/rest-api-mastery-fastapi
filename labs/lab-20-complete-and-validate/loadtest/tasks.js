// k6: sign in once as a seeded user, then ask for the task list as fast as 20 virtual users can.
// Started by `docker compose run --rm --no-deps loadtest` (see README.md in this folder).
import http from "k6/http";
import { check } from "k6";
import { Rate } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "http://api:8000";
const EMAIL = __ENV.LOGIN_EMAIL || "bulk@example.com"; // made by `python -m app.seed --bulk 5000`
const PASSWORD = __ENV.LOGIN_PASSWORD || "Password123!"; // the seed's fake password

const cacheHits = new Rate("cache_hits"); // the share of answers that carried X-Cache: hit

export const options = {
  vus: 20,
  duration: "20s",
  thresholds: { checks: ["rate>0.99"] }, // fails the run if answers were not 200
  summaryTrendStats: ["avg", "med", "p(95)", "max"],
};

export function setup() {
  const login = http.post(`${BASE_URL}/api/v1/auth/login`, { username: EMAIL, password: PASSWORD });
  check(login, { "signed in": (r) => r.status === 200 });
  return { token: login.json("access_token") };
}

export default function (data) {
  const response = http.get(`${BASE_URL}/api/v1/tasks?limit=100`, {
    headers: { Authorization: `Bearer ${data.token}` },
  });
  check(response, { "status is 200": (r) => r.status === 200 });
  cacheHits.add(response.headers["X-Cache"] === "hit");
}
