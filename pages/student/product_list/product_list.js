const distanceLabels = document.querySelectorAll(
  ".distance[data-latitude][data-longitude]"
);
const meters = new Intl.NumberFormat("ko-KR");

function distanceInMeters(from, latitude, longitude) {
  const radians = Math.PI / 180;
  const latDelta = (latitude - from.latitude) * radians;
  const lngDelta = (longitude - from.longitude) * radians;

  const a = Math.sin(latDelta / 2) ** 2
    + Math.cos(from.latitude * radians) * Math.cos(latitude * radians)
    * Math.sin(lngDelta / 2) ** 2;

  return Math.round(6371000 * 2 * Math.asin(Math.sqrt(Math.min(1, a))));
}

if (distanceLabels.length && navigator.geolocation) {
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      distanceLabels.forEach((label) => {
        const distance = distanceInMeters(
          coords,
          Number(label.dataset.latitude),
          Number(label.dataset.longitude)
        );
        label.textContent = `${meters.format(distance)}m`;
        label.hidden = false;
      });
    },
    () => {},
    { timeout: 10000 }
  );
}