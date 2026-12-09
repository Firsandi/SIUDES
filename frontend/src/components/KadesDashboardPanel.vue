<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  createFinanceEventSource,
  getFinanceInvoices,
  getFinanceSummary,
  getUnitMaster,
} from '../services/api'

const props = defineProps({
  searchQuery: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['switch-role'])

const UNIT_ORDER = ['AIR', 'ALSINTAN', 'SAMPAH']

const UNIT_META = {
  AIR: {
    short: 'AIR',
    label: 'Air Bersih',
    measure: 'm³',
    dotClass: 'bg-air',
    badgeClass: 'bg-air text-white',
    bubbleClass: 'bg-air text-white',
  },
  ALSINTAN: {
    short: 'ALS',
    label: 'Sewa Alsintan',
    measure: 'jam',
    dotClass: 'bg-alsintan',
    badgeClass: 'bg-alsintan text-white',
    bubbleClass: 'bg-lime text-ink',
  },
  SAMPAH: {
    short: 'SMP',
    label: 'Pengelolaan Sampah',
    measure: 'bulan',
    dotClass: 'bg-sampah',
    badgeClass: 'bg-sampah text-white',
    bubbleClass: 'bg-white text-ink',
  },
}

const summary = ref({
  total_revenue: '0.00',
  total_unpaid: '0.00',
  by_unit: {},
})
const invoices = ref([])
const customerMap = ref({})
const tariffMap = ref({})

const loading = ref(true)
const loadError = ref(null)
const lastUpdatedAt = ref(null)

// SSE state
const sseStatus = ref('connecting') // 'connecting' | 'live' | 'reconnecting'
const recentEvents = ref([])
const highlightedCode = ref(null)

let eventSource = null
let highlightTimer = null
let refreshInFlight = false
let refreshQueued = false

function toNumber(value) {
  const n = Number(value ?? 0)
  return Number.isFinite(n) ? n : 0
}

function formatRupiah(value) {
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(toNumber(value))
}

function formatCompactRupiah(value) {
  const n = toNumber(value)
  if (n >= 1_000_000_000) {
    return `Rp ${(n / 1_000_000_000).toLocaleString('id-ID', { maximumFractionDigits: 2 })} M`
  }
  if (n >= 1_000_000) {
    return `Rp ${(n / 1_000_000).toLocaleString('id-ID', { maximumFractionDigits: 2 })} Jt`
  }
  if (n >= 1_000) {
    return `Rp ${(n / 1_000).toLocaleString('id-ID', { maximumFractionDigits: 1 })} Rb`
  }
  return formatRupiah(n)
}

function formatTime(dateOrIso) {
  if (!dateOrIso) return '-'
  const dt = dateOrIso instanceof Date ? dateOrIso : new Date(dateOrIso)
  if (Number.isNaN(dt.getTime())) return '-'
  return dt.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function formatDateTime(isoString) {
  if (!isoString) return '-'
  const dt = new Date(isoString)
  if (Number.isNaN(dt.getTime())) return isoString
  return dt.toLocaleString('id-ID', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function getCustomerName(code) {
  return customerMap.value[code]?.name || ''
}

function getUnitLabel(unitType) {
  return tariffMap.value[unitType]?.unit_name || UNIT_META[unitType]?.label || unitType
}

function formatUsageDetail(inv) {
  const tariff = tariffMap.value[inv.unit_type]
  const rawMeasure = tariff?.unit_measure || UNIT_META[inv.unit_type]?.measure || 'unit'
  const measure = rawMeasure === 'm3' ? 'm³' : rawMeasure
  const amount = toNumber(inv.usage_amount).toLocaleString('id-ID', {
    maximumFractionDigits: 2,
  })
  return `${amount} ${measure} × ${formatRupiah(inv.tariff_rate)}`
}

const totalRevenue = computed(() => toNumber(summary.value.total_revenue))
const totalUnpaid = computed(() => toNumber(summary.value.total_unpaid))
const totalIssued = computed(() => totalRevenue.value + totalUnpaid.value)

const unitBreakdown = computed(() =>
  UNIT_ORDER.map((unitType) => {
    const entry = summary.value.by_unit?.[unitType] || { paid: '0.00', unpaid: '0.00' }
    const paid = toNumber(entry.paid)
    const unpaid = toNumber(entry.unpaid)
    const total = paid + unpaid
    return {
      unitType,
      label: getUnitLabel(unitType),
      paid,
      unpaid,
      total,
      meta: UNIT_META[unitType],
    }
  })
)

const totalInvoicesCount = computed(() => invoices.value.length)
const paidInvoicesCount = computed(
  () => invoices.value.filter((inv) => inv.status === 'PAID').length
)
const unpaidInvoicesCount = computed(
  () => invoices.value.filter((inv) => inv.status === 'UNPAID').length
)

const paidRatioPercent = computed(() => {
  if (totalInvoicesCount.value === 0) return 0
  return Math.round((paidInvoicesCount.value / totalInvoicesCount.value) * 100)
})

const revenueProgressPercent = computed(() => {
  if (totalIssued.value <= 0) return 0
  return Math.min(100, Math.round((totalRevenue.value / totalIssued.value) * 100))
})

const filteredInvoices = computed(() => {
  const q = props.searchQuery.trim().toLowerCase()
  const list = !q
    ? invoices.value
    : invoices.value.filter((inv) => {
        const custName = getCustomerName(inv.customer_code).toLowerCase()
        const unitLabel = getUnitLabel(inv.unit_type).toLowerCase()
        return (
          inv.invoice_code.toLowerCase().includes(q) ||
          inv.customer_code.toLowerCase().includes(q) ||
          custName.includes(q) ||
          inv.unit_type.toLowerCase().includes(q) ||
          unitLabel.includes(q) ||
          inv.status.toLowerCase().includes(q)
        )
      })
  return list.slice(0, 12)
})

async function loadMasterLookup() {
  try {
    const master = await getUnitMaster()
    const cMap = {}
    for (const c of master?.customers || []) {
      cMap[c.customer_code] = c
    }
    const tMap = {}
    for (const t of master?.tariffs || []) {
      tMap[t.unit_type] = t
    }
    customerMap.value = cMap
    tariffMap.value = tMap
  } catch {
    // Opsional untuk melengkapi nama pelanggan & satuan tarif
  }
}

async function fetchDashboardData({ silent = false } = {}) {
  if (refreshInFlight) {
    refreshQueued = true
    return
  }

  refreshInFlight = true
  if (!silent) {
    loading.value = true
  }
  loadError.value = null

  try {
    const [sumData, invData] = await Promise.all([
      getFinanceSummary(),
      getFinanceInvoices('ALL'),
    ])
    if (sumData) {
      summary.value = sumData
    }
    invoices.value = Array.isArray(invData) ? invData : []
    lastUpdatedAt.value = new Date()
  } catch (err) {
    loadError.value = {
      code: err.code || 'API_ERROR',
      message: err.message || 'Gagal memuat data dashboard dari finance-service.',
    }
  } finally {
    loading.value = false
    refreshInFlight = false
    if (refreshQueued) {
      refreshQueued = false
      fetchDashboardData({ silent: true })
    }
  }
}

function connectSse() {
  disconnectSse()
  sseStatus.value = 'connecting'

  try {
    eventSource = createFinanceEventSource('KEPALA_DESA')
  } catch {
    sseStatus.value = 'reconnecting'
    return
  }

  eventSource.onopen = () => {
    sseStatus.value = 'live'
  }

  eventSource.onerror = () => {
    // Native EventSource otomatis mencoba reconnect
    sseStatus.value = 'reconnecting'
  }

  eventSource.addEventListener('invoice_updated', (event) => {
    sseStatus.value = 'live'
    try {
      const parsed = JSON.parse(event.data)
      const payload = parsed?.data || parsed
      if (payload?.invoice_code) {
        recentEvents.value.unshift({
          id: `${payload.invoice_code}-${Date.now()}`,
          invoice_code: payload.invoice_code,
          status: payload.status || 'UPDATED',
          receivedAt: formatTime(new Date()),
        })
        if (recentEvents.value.length > 6) {
          recentEvents.value.length = 6
        }

        highlightedCode.value = payload.invoice_code
        if (highlightTimer) clearTimeout(highlightTimer)
        highlightTimer = setTimeout(() => {
          highlightedCode.value = null
        }, 4000)
      }
    } catch {
      // Tetap refresh meskipun payload tidak standar
    }

    fetchDashboardData({ silent: true })
  })
}

function disconnectSse() {
  if (eventSource) {
    eventSource.close()
    eventSource = null
  }
  if (highlightTimer) {
    clearTimeout(highlightTimer)
    highlightTimer = null
  }
}

onMounted(() => {
  loadMasterLookup()
  fetchDashboardData()
  connectSse()
})

onUnmounted(() => {
  disconnectSse()
})
</script>

<template>
  <section class="flex flex-col gap-3">
    <!-- ERROR BANNER -->
    <div
      v-if="loadError"
      class="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-3.5 text-xs text-red-800"
    >
      <div>
        <span class="font-semibold">Gagal memuat ringkasan ({{ loadError.code }}):</span>
        {{ loadError.message }}
      </div>
      <button
        type="button"
        class="rounded-full bg-red-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-red-800"
        @click="fetchDashboardData()"
      >
        Muat Ulang
      </button>
    </div>

    <!-- BENTO ROW 1: PROPORSI PENDAPATAN PER UNIT + LIVE SSE MONITOR -->
    <div class="grid grid-cols-1 gap-3 lg:grid-cols-12">
      <!-- PROPORSI PENDAPATAN UNIT (.c-peri) -->
      <article
        class="card c-peri in p-6 lg:col-span-7 flex flex-col justify-between gap-6 sm:flex-row sm:items-center"
      >
        <div class="flex flex-col justify-between gap-5">
          <div>
            <span class="tag bg-white/80">Konsolidasi 3 Unit Usaha</span>
            <h1 class="mt-2.5 text-2xl font-medium tracking-tight text-ink">
              Proporsi Pendapatan Desa
            </h1>
            <p class="mt-1 text-xs text-ink/75">
              Total terbit: <b>{{ formatRupiah(totalIssued) }}</b>
              <template v-if="lastUpdatedAt">
                · Update {{ formatTime(lastUpdatedAt) }}
              </template>
            </p>
          </div>

          <ul class="m-0 flex list-none flex-col gap-2.5 p-0 text-xs text-ink">
            <li
              v-for="item in unitBreakdown"
              :key="item.unitType"
              class="flex flex-col gap-0.5"
            >
              <div class="flex items-center gap-2 font-semibold">
                <span class="h-2.5 w-2.5 flex-none rounded-full" :class="item.meta.dotClass"></span>
                <span>{{ item.unitType }} — {{ formatRupiah(item.total) }}</span>
              </div>
              <div class="pl-4 text-[11px] text-ink/70">
                Lunas: <b>{{ formatRupiah(item.paid) }}</b> · Piutang:
                <b>{{ formatRupiah(item.unpaid) }}</b>
              </div>
            </li>
          </ul>
        </div>

        <!-- GELEMBUNG RINGKASAN PER UNIT -->
        <div class="relative mx-auto h-56 w-64 flex-none sm:mx-0">
          <div
            class="absolute right-0 top-3 flex h-36 w-36 flex-col items-center justify-center rounded-full bg-air px-2 text-center text-white shadow-md"
          >
            <span class="text-sm font-semibold">
              {{ formatCompactRupiah(unitBreakdown[0]?.total) }}
            </span>
            <span class="text-[11px] opacity-85">AIR BERSIH</span>
          </div>
          <div
            class="absolute bottom-1 left-4 flex h-28 w-28 flex-col items-center justify-center rounded-full bg-lime px-2 text-center text-ink shadow-sm"
          >
            <span class="text-xs font-semibold">
              {{ formatCompactRupiah(unitBreakdown[1]?.total) }}
            </span>
            <span class="text-[10px] font-medium opacity-80">ALSINTAN</span>
          </div>
          <div
            class="absolute left-6 top-1 flex h-20 w-20 flex-col items-center justify-center rounded-full bg-white px-1 text-center text-ink shadow-sm"
          >
            <span class="text-[11px] font-semibold">
              {{ formatCompactRupiah(unitBreakdown[2]?.total) }}
            </span>
            <span class="text-[9px] font-semibold text-sampah">SAMPAH</span>
          </div>
        </div>
      </article>

      <!-- LIVE SSE MONITOR (DARK INK CARD) -->
      <article
        class="card in bg-ink p-6 text-white lg:col-span-5 flex flex-col justify-between gap-4"
      >
        <div class="flex items-center justify-between gap-2">
          <div>
            <div class="text-sm font-medium">Real-Time Stream (SSE)</div>
            <div class="text-[11px] text-white/55">
              <code>GET /api/finance/stream</code>
            </div>
          </div>
          <span
            class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-bold"
            :class="
              sseStatus === 'live'
                ? 'bg-lime text-ink'
                : sseStatus === 'connecting'
                  ? 'bg-peri text-ink'
                  : 'bg-amber-300 text-ink'
            "
          >
            <span
              class="h-1.5 w-1.5 rounded-full"
              :class="
                sseStatus === 'live'
                  ? 'animate-pulse bg-forest'
                  : 'bg-ink'
              "
            ></span>
            {{
              sseStatus === 'live'
                ? 'SSE LIVE'
                : sseStatus === 'connecting'
                  ? 'MENGHUBUNGKAN'
                  : 'MENYAMBUNG ULANG'
            }}
          </span>
        </div>

        <!-- LOG EVENT SSE -->
        <div class="flex flex-1 flex-col gap-2">
          <div
            v-if="recentEvents.length === 0"
            class="flex flex-1 flex-col items-center justify-center rounded-2xl bg-white/5 px-4 py-6 text-center text-xs text-white/65"
          >
            <span>Menunggu event <code>invoice_updated</code>...</span>
            <span class="mt-1 text-[11px] text-white/45">
              Dashboard otomatis ter-update saat ada tagihan baru atau pelunasan kasir.
            </span>
          </div>

          <ul v-else class="m-0 flex list-none flex-col gap-1.5 p-0">
            <li
              v-for="ev in recentEvents"
              :key="ev.id"
              class="flex items-center justify-between gap-2 rounded-xl bg-white/10 px-3 py-2 text-[11px]"
            >
              <div class="min-w-0 truncate">
                <code class="text-lime">{{ ev.invoice_code }}</code>
              </div>
              <div class="flex flex-none items-center gap-2">
                <span
                  class="rounded-full px-2 py-0.5 text-[10px] font-bold"
                  :class="
                    ev.status === 'PAID'
                      ? 'bg-lime text-ink'
                      : 'bg-amber-300 text-ink'
                  "
                >
                  {{ ev.status }}
                </span>
                <span class="text-white/55">{{ ev.receivedAt }}</span>
              </div>
            </li>
          </ul>
        </div>

        <div
          class="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3 text-[11px] text-white/75"
        >
          <span>Total: {{ totalInvoicesCount }}</span>
          <span class="text-lime">● Lunas: {{ paidInvoicesCount }}</span>
          <span class="text-amber-300">● Piutang: {{ unpaidInvoicesCount }}</span>
        </div>
      </article>
    </div>

    <!-- BENTO ROW 2: RASIO PELUNASAN & PIUTANG + STREAM TAGIHAN TERBARU -->
    <div class="grid grid-cols-1 gap-3 lg:grid-cols-12">
      <!-- KOLOM KIRI BERTUMPUK -->
      <div class="flex flex-col gap-3 lg:col-span-5">
        <article class="card c-lime in p-5 flex items-center justify-between gap-4">
          <div class="flex flex-col gap-1.5">
            <span class="tag bg-white/60 self-start">Rasio Pelunasan</span>
            <div class="text-lg font-semibold text-ink">
              {{ paidInvoicesCount }} / {{ totalInvoicesCount }} Tagihan Lunas
            </div>
            <div class="text-xs text-ink/75">
              Pemasukan lunas: <b>{{ formatRupiah(totalRevenue) }}</b>
            </div>
            <button
              type="button"
              class="btn-black mt-1 self-start !px-3.5 !py-1.5 !text-xs"
              @click="emit('switch-role', 'KASIR')"
            >
              Buka Kasir ↗
            </button>
          </div>
          <div class="relative flex-none">
            <div
              class="grid h-20 w-20 place-items-center rounded-full border-[5px] border-forest bg-white text-lg font-bold text-forest"
            >
              {{ paidRatioPercent }}%
            </div>
            <span
              class="absolute -right-1 -top-1 rounded-full bg-ink px-2 py-0.5 text-[10px] font-bold text-white"
            >
              {{ paidInvoicesCount }}/{{ totalInvoicesCount }}
            </span>
          </div>
        </article>

        <article class="card c-white in p-5 flex flex-1 flex-col justify-between gap-4">
          <div class="flex items-center justify-between gap-2">
            <div>
              <div class="text-sm font-semibold text-ink">Total Piutang (UNPAID)</div>
              <div class="text-[11px] text-muted">Menunggu pelunasan di Loket Kasir</div>
            </div>
            <span class="text-base font-bold text-alsintan">
              {{ formatRupiah(totalUnpaid) }}
            </span>
          </div>

          <div class="pt-5">
            <div class="relative h-3 w-full rounded-full bg-frame">
              <span
                class="absolute -top-7 -translate-x-1/2 whitespace-nowrap rounded-full bg-ink px-2.5 py-0.5 text-[10px] font-semibold text-white transition-all"
                :style="{ left: `${Math.min(90, Math.max(12, revenueProgressPercent))}%` }"
              >
                Lunas {{ formatCompactRupiah(totalRevenue) }}
              </span>
              <div
                class="h-3 rounded-full bg-forest transition-all duration-500"
                :style="{ width: `${revenueProgressPercent}%` }"
              ></div>
            </div>
          </div>

          <div class="flex items-center justify-between text-[11px] font-medium text-muted">
            <span>Rp 0</span>
            <span>Total Terbit {{ formatCompactRupiah(totalIssued) }}</span>
          </div>
        </article>
      </div>

      <!-- KOLOM KANAN: STREAM TAGIHAN TERBARU -->
      <article class="card c-white in p-6 lg:col-span-7 flex flex-col gap-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="m-0 text-base font-semibold text-ink">
            Stream Tagihan Terbaru
          </h2>
          <div class="flex items-center gap-2">
            <span class="tag">GET /api/finance/invoices</span>
            <button
              type="button"
              class="rounded-full bg-frame px-3 py-1 text-xs font-medium text-ink transition hover:bg-peri/40"
              :disabled="loading"
              @click="fetchDashboardData()"
            >
              {{ loading ? 'Memuat...' : 'Segarkan' }}
            </button>
          </div>
        </div>

        <div
          v-if="loading && invoices.length === 0"
          class="flex flex-col gap-2.5"
        >
          <div
            v-for="n in 4"
            :key="n"
            class="h-14 animate-pulse rounded-2xl bg-frame"
          ></div>
        </div>

        <div
          v-else-if="filteredInvoices.length === 0"
          class="flex flex-1 items-center justify-center rounded-2xl bg-frame p-8 text-center text-xs text-muted"
        >
          {{
            searchQuery.trim()
              ? `Tidak ada tagihan yang cocok dengan "${searchQuery}".`
              : 'Belum ada transaksi tagihan tercatat di finance-service.'
          }}
        </div>

        <div v-else class="flex flex-col gap-2.5">
          <div
            v-for="inv in filteredInvoices"
            :key="inv.invoice_code"
            class="flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 text-xs transition-all"
            :class="
              highlightedCode === inv.invoice_code
                ? 'bg-lime/60 ring-2 ring-forest'
                : 'bg-frame'
            "
          >
            <div class="flex min-w-0 items-center gap-3">
              <span
                class="grid h-9 w-9 flex-none place-items-center rounded-full text-[10px] font-bold"
                :class="UNIT_META[inv.unit_type]?.badgeClass || 'bg-ink text-white'"
              >
                {{ UNIT_META[inv.unit_type]?.short || inv.unit_type.slice(0, 3) }}
              </span>
              <div class="min-w-0">
                <div class="font-semibold text-ink">
                  {{ inv.customer_code }}
                  <span v-if="getCustomerName(inv.customer_code)" class="font-medium text-ink/80">
                    · {{ getCustomerName(inv.customer_code) }}
                  </span>
                </div>
                <div class="truncate text-[11px] text-muted">
                  <code>{{ inv.invoice_code }}</code> · {{ getUnitLabel(inv.unit_type) }} ·
                  {{ formatUsageDetail(inv) }}
                </div>
              </div>
            </div>

            <div class="flex items-center gap-2.5">
              <div class="text-right">
                <div class="text-sm font-bold text-ink">
                  {{ formatRupiah(inv.total_amount) }}
                </div>
                <div class="text-[10px] text-muted">
                  {{ formatDateTime(inv.paid_at || inv.issued_at) }}
                </div>
              </div>
              <span
                class="rounded-full px-2.5 py-1 text-[10px] font-bold"
                :class="
                  inv.status === 'PAID'
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-amber-100 text-amber-800'
                "
              >
                {{ inv.status === 'PAID' ? 'LUNAS' : 'BELUM LUNAS' }}
              </span>
            </div>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>
