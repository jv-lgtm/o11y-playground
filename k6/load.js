import http from 'k6/http';
export const options = {
  scenarios: {
    steady: { executor: 'constant-arrival-rate', rate: 5, timeUnit: '1s',
              duration: '24h', preAllocatedVUs: 20, maxVUs: 100 },
  },
};
export default function () {
  http.get(`${__ENV.BASE_URL || 'http://demo-api:8000'}/checkout`);
}
