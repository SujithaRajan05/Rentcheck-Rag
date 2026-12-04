import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const HEALTH_PAYLOAD = {
  status: "ok",
  version: "0.1.0",
  index_ready: true,
  disclaimer:
    "Disclaimer: RentCheck provides general legal information based on statutory text, not legal advice.",
};

const ANALYZE_PAYLOAD = {
  language: "en",
  clause_count: 3,
  redaction_counts: { phone: 1, email: 0, id_12: 0 },
  clauses: [
    {
      clause_text: "1. Tenant shall pay a refundable security deposit of 10 months rent.",
      clause_type: "security_deposit",
      risk: "red",
      explanation_en: "Exceeds the three-month cap mentioned in Section 11.",
      explanation_ta: "பிரிவு 11-ன் மூன்று மாத வரம்பை விட அதிகம்.",
      citations: ["tn-tenancy-2017-s11"],
      confidence: 0.92,
      refused: false,
      blocked: false,
      refusal_reason: "",
      sources: [
        {
          id: "tn-tenancy-2017-s11",
          type: "section",
          text: "11. (1) Save an agreement to the contrary, it shall be unlawful to charge a security deposit in excess of three times the monthly rent.",
          score: 0.91,
          attached: false,
          human_verified: true,
          source_url: "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
      ],
      disclaimer: HEALTH_PAYLOAD.disclaimer,
    },
    {
      clause_text: "2. Notice period of two months required from either party.",
      clause_type: "notice_period",
      risk: "yellow",
      explanation_en: "Check written notice terms against Section 21 and Section 29.",
      explanation_ta: "",
      citations: ["tn-tenancy-2017-s29"],
      confidence: 0.81,
      refused: false,
      blocked: false,
      refusal_reason: "",
      sources: [
        {
          id: "tn-tenancy-2017-s29",
          type: "section",
          text: "29. Written notice requirements on giving up possession.",
          score: 0.8,
          attached: false,
          human_verified: false,
          source_url: "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
      ],
      disclaimer: HEALTH_PAYLOAD.disclaimer,
    },
    {
      clause_text: "3. Landlord shall keep the structure in good repair.",
      clause_type: "repairs",
      risk: "green",
      explanation_en: "Aligned with statutory repair duties under Section 15.",
      explanation_ta: "",
      citations: ["tn-tenancy-2017-s15"],
      confidence: 0.89,
      refused: false,
      blocked: false,
      refusal_reason: "",
      sources: [
        {
          id: "tn-tenancy-2017-s15",
          type: "section",
          text: "15. Obligations of landlord and tenant for repairs.",
          score: 0.87,
          attached: false,
          human_verified: true,
          source_url: "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
      ],
      disclaimer: HEALTH_PAYLOAD.disclaimer,
    },
  ],
  disclaimer: HEALTH_PAYLOAD.disclaimer,
  disclaimer_ta: "பொறுப்புத் துறப்பு: இது சட்ட ஆலோசனை அல்ல.",
};

describe("RentCheck Frontend", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url) => {
        const target = String(url);
        if (target.endsWith("/health")) {
          return new Response(JSON.stringify(HEALTH_PAYLOAD), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        if (target.endsWith("/extract-text")) {
          return new Response(
            JSON.stringify({
              redacted_text: "1. Tenant [PHONE] pays Rs. 15,000.",
              redaction_counts: { phone: 1, email: 1, id_12: 1 },
              disclaimer: HEALTH_PAYLOAD.disclaimer,
              disclaimer_ta: "பொறுப்புத் துறப்பு: இது சட்ட ஆலோசனை அல்ல.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (target.endsWith("/analyze") || target.endsWith("/analyze-text")) {
          return new Response(JSON.stringify(ANALYZE_PAYLOAD), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        if (target.endsWith("/ask")) {
          return new Response(
            JSON.stringify({
              question: "Can a landlord cut water supply?",
              answer_en: "Section 20 bars withholding essential supplies without just and sufficient cause.",
              answer_ta: "",
              citations: ["tn-tenancy-2017-s20"],
              confidence: 0.9,
              answered: true,
              refused: false,
              blocked: false,
              refusal_reason: "",
              sources: [
                {
                  id: "tn-tenancy-2017-s20",
                  type: "section",
                  text: "20. Landlord not to cut off or withhold essential supply or service.",
                  score: 0.93,
                  attached: false,
                  human_verified: true,
                  source_url: "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
                },
              ],
              disclaimer: HEALTH_PAYLOAD.disclaimer,
              disclaimer_ta: "பொறுப்புத் துறப்பு: இது சட்ட ஆலோசனை அல்ல.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (target.endsWith("/draft-notice")) {
          return new Response(
            JSON.stringify({
              template_type: "repair_request",
              subject: "Written Request for Necessary Repairs (Section 15)",
              draft_en: "Dear Landlord,\nPlease fix the leaking pipe under Section 15.",
              draft_ta: "",
              citations: ["tn-tenancy-2017-s15"],
              disclaimer: HEALTH_PAYLOAD.disclaimer,
              disclaimer_ta: "பொறுப்புத் துறப்பு: இது சட்ட ஆலோசனை அல்ல.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response("Not Found", { status: 404 });
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows disclaimers on every screen and supports privacy review + colour-coded clauses with sources", async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/API & Law Index Ready/i)).toBeInTheDocument();
    });

    // Single clean disclaimer visible on landing view (no duplicate top banner)
    expect(screen.queryByTestId("disclaimer-banner")).not.toBeInTheDocument();
    expect(screen.getByTestId("disclaimer-footer")).toHaveTextContent(/not legal advice/i);

    // Upload file & trigger Extract & Review Privacy
    const fileInput = screen.getByTestId("agreement-file-input");
    const mockFile = new File(["1. Tenant 9876543210 pays Rs. 15,000."], "lease.txt", {
      type: "text/plain",
    });
    fireEvent.change(fileInput, { target: { files: [mockFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Extract & Review Privacy/i }));

    await waitFor(() => {
      expect(screen.getByTestId("redaction-summary")).toHaveTextContent("Phones: 1");
    });

    // Analyze reviewed text
    fireEvent.click(screen.getByRole("button", { name: /Analyze Reviewed Text/i }));

    await waitFor(() => {
      expect(screen.getByTestId("analysis-results")).toBeInTheDocument();
    });

    // Colour-coded badges (red, yellow, green) & sources on detail panel
    expect(screen.getByTestId("risk-badge-red")).toBeInTheDocument();
    expect(screen.getByTestId("risk-badge-yellow")).toBeInTheDocument();
    expect(screen.getByTestId("risk-badge-green")).toBeInTheDocument();
    expect(screen.getByTestId("clause-detail-panel")).toHaveTextContent("Exceeds the three-month cap");
    expect(screen.getByTestId("sources-panel")).toHaveTextContent("tn-tenancy-2017-s11");
    expect(screen.getByRole("link", { name: /Official PDF \/ Source/i })).toHaveAttribute(
      "href",
      "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf"
    );

    // Switch language to தமிழ் and check disclaimer in Tamil appears
    fireEvent.click(screen.getByRole("button", { name: "தமிழ்" }));
    expect(screen.getByTestId("disclaimer-footer")).toHaveTextContent(/பொறுப்புத் துறப்பு/);
    expect(screen.getByTestId("clause-detail-panel")).toHaveTextContent("பிரிவு 11-ன் மூன்று மாத வரம்பை விட அதிகம்.");

    // Switch to Ask tab -> verify disclaimer stays visible, trap chip removed, & Q&A works
    fireEvent.click(screen.getByRole("button", { name: /சட்டக் கேள்விகள்/i }));
    expect(screen.getByTestId("disclaimer-footer")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Rent Court|வாடகை நீதிமன்றம்/i })).not.toBeInTheDocument();
    const askInput = screen.getByRole("textbox");
    fireEvent.change(askInput, { target: { value: "Can a landlord cut water supply?" } });
    fireEvent.click(screen.getByRole("button", { name: /கேள்வி கேளுங்கள்/i }));

    await waitFor(() => {
      expect(screen.getByTestId("ask-result")).toHaveTextContent("tn-tenancy-2017-s20");
    });

    // Switch to Draft Notice tab -> verify disclaimer stays visible & notice works
    fireEvent.click(screen.getByRole("button", { name: /அறிவிப்பு வரைவு/i }));
    expect(screen.getByTestId("disclaimer-footer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /அறிவிப்பு வரைவை உருவாக்கு/i }));

    await waitFor(() => {
      expect(screen.getByTestId("notice-preview")).toHaveTextContent("Written Request for Necessary Repairs");
    });
  });
});
