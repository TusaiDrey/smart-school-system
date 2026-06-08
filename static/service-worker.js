self.addEventListener("install", () => {
    console.log("Smart School Service Worker Installed");
});

self.addEventListener("fetch", (event) => {
    event.respondWith(fetch(event.request));
});