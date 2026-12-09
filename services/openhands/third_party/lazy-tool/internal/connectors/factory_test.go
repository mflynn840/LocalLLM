package connectors

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"

	"lazy-tool/pkg/models"
)

func TestFactory_HTTPReuseSharesRunner(t *testing.T) {
	f := NewFactory(FactoryOpts{HTTPReuseUpstreamSession: true}).(*factoryImpl)
	defer func() { _ = f.Close() }()
	ctx := context.Background()
	src := models.Source{
		ID: "g", Type: models.SourceTypeGateway, Transport: models.TransportHTTP,
		URL: "http://127.0.0.1:9/mcp",
	}
	if _, err := f.New(ctx, src); err != nil {
		t.Fatal(err)
	}
	if _, err := f.New(ctx, src); err != nil {
		t.Fatal(err)
	}
	if len(f.holders) != 1 {
		t.Fatalf("holders: %d", len(f.holders))
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	if f.holders != nil {
		t.Fatalf("holders should clear: %v", f.holders)
	}
}

func TestFactory_HTTPSourceHeadersAndRedirectProtection(t *testing.T) {
	var downstreamHits int
	downstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		downstreamHits++
		w.WriteHeader(http.StatusOK)
	}))
	defer downstream.Close()

	var receivedCredential string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		receivedCredential = r.Header.Get("X-API-Key")
		http.Redirect(w, r, downstream.URL, http.StatusFound)
	}))
	defer upstream.Close()

	f := NewFactory(FactoryOpts{})
	defer func() { _ = f.Close() }()
	connector, err := f.New(context.Background(), models.Source{
		ID: "memory", Type: models.SourceTypeGateway, Transport: models.TransportHTTP,
		URL: upstream.URL, Headers: map[string]string{"X-API-Key": "test-secret"},
	})
	if err != nil {
		t.Fatal(err)
	}
	base := connector.(*baseConnector)
	response, err := base.httpClient.Get(upstream.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusFound {
		t.Fatalf("redirect response status: %d", response.StatusCode)
	}
	if receivedCredential != "test-secret" {
		t.Fatalf("upstream credential: %q", receivedCredential)
	}
	if downstreamHits != 0 {
		t.Fatalf("credential-bearing client followed redirect to downstream %d times", downstreamHits)
	}
}

func TestFactory_CloseNoReuse(t *testing.T) {
	f := NewFactory(FactoryOpts{})
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
}
