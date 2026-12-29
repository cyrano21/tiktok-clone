import { NextRequest, NextResponse } from 'next/server';

import { sanitizeProductVideoBridge } from '@/services/approvedProductVideos';
import { isOrchidyBridgeProductUsable } from '@/services/orchidyCatalogIntegrity';

export const dynamic = 'force-dynamic';

type ProductResponse = Record<string, unknown>;

function resolveOrchidyBaseUrl() {
  const raw =
    process.env.ORCHIDY_API_BASE_URL ||
    process.env.NEXT_PUBLIC_ORCHIDY_BASE_URL ||
    'https://orchidy.fr';
  return raw.replace(/\/$/, '');
}

export async function GET(
  _request: NextRequest,
  { params }: { params: { id: string } },
) {
  const id = String(params.id || '').trim();
  const market = _request.nextUrl.searchParams.get('market') || 'FR';
  const localityId = _request.nextUrl.searchParams.get('localityId');
  if (!id) {
    return NextResponse.json(
      { success: false, source: 'orchidy', error: 'ORCHIDY_PRODUCT_ID_REQUIRED' },
      { status: 400 },
    );
  }

  try {
    const response = await fetch(
      `${resolveOrchidyBaseUrl()}/api/integrations/orky/products/${encodeURIComponent(id)}?market=${encodeURIComponent(market)}${localityId ? `&localityId=${encodeURIComponent(localityId)}` : ''}`,
      { headers: { accept: 'application/json' }, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10000) },
    );
    const payload = await response.json().catch(() => null) as ProductResponse | null;
    if (!response.ok || !payload) {
      return NextResponse.json(
        { success: false, source: 'orchidy', error: 'ORCHIDY_PRODUCT_UNAVAILABLE' },
        { status: 502 },
      );
    }

    const product = (payload as any).product ?? payload;
    const exactIdentity=[product?.id, product?.publishedItemId, product?.catalogProductOriginId, product?.slug].includes(id);
    if (!exactIdentity) return NextResponse.json({success:false,source:'orchidy',error:'ORCHIDY_PRODUCT_IDENTITY_MISMATCH'},{status:404});
    const clean = sanitizeProductVideoBridge(product, true);
    if (!isOrchidyBridgeProductUsable(clean, market)) {
      return NextResponse.json(
        { success: false, source: 'orchidy', error: 'ORCHIDY_PRODUCT_NOT_PUBLISHABLE' },
        { status: 404 },
      );
    }

    return NextResponse.json({
      success: true,
      source: 'orchidy',
      product:clean,
    });
  } catch {
    return NextResponse.json(
      { success: false, source: 'orchidy', error: 'ORCHIDY_PRODUCT_UNAVAILABLE' },
      { status: 502 },
    );
  }
}
