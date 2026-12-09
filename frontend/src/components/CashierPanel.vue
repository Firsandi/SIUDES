<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  getFinanceInvoices,
  getFinanceSummary,
  getUnitMaster,
  payFinanceInvoice,
} from '../services/api'

const props = defineProps({
  searchQuery: {
    type: String,
    default: '',
  },
})

const STATUS_FILTERS = [
  { value: 'ALL', label: 'Semua' },
  { value: 'UNPAID', label: 'Belum Lunas' },
  { value: 'PAID', label: 'Lunas' },
]

const UNIT_META = {
  AIR: { short: 'AIR', label: 'Air Bersih', measure: 'm³', badgeClass: 'bg-air text-white' },
  SAMPAH: { short: 'SMP', label: 'Pengelolaan Sampah', measure: 'bulan', badgeClass: 'bg-sampah text-white' },
  ALSINTAN: { short: 'ALS', label: 'Sewa Alsintan', measure: 'jam', badgeClass: 'bg-alsintan text-white' },
}

const statusFilter = ref('ALL')
const invoices = ref([])
const summary = ref({
  total_revenue: '0.00',
  total_unpaid: '0.00',
  by_unit: {},
})
const customerMap = ref({})
const tariffMap = ref({})

const loading = ref(true)
const loadError = ref(null)
const payingCode = ref(null)
const feedback = ref(null) // { type: 'success' | 'conflict' | 'error', title: string, detail: string }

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

function formatDateTime(isoString) {
  if (!isoString) return '-'
  const dt = new Date(isoString)
  if (Number.isNaN(dt.getTime())) return isoString
  return dt.toLocaleString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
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

function getCustomerName(customerCode) {
  return customerMap.value[customerCode]?.name || ''
}

function getUnitLabel(unitType) {
  return tariffMap.value[unitType]?.unit_name || UNIT_META[unitType]?.label || unitType
}

const filteredInvoices = computed(() => {
  const q = props.searchQuery.trim().toLowerCase()
  if (!q) return invoices.value
  return invoices.value.filter((inv) => {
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
})

const unpaidCountInView = computed(
  () => invoices.value.filter((inv) => inv.status === 'UNPAID').length
)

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
    // Master lookup bersifat opsional untuk melengkapi nama pelanggan/tarif
  }
}

async function loadData() {
  loading.value = true
  loadError.value = null
  try {
    const [invData, sumData] = await Promise.all([
      getFinanceInvoices(statusFilter.value),
      getFinanceSummary(),
    ])
    invoices.value = Array.isArray(invData) ? invData : []
    if (sumData) {
      summary.value = sumData
    }
  } catch (err) {
    loadError.value = {
      code: err.code || 'API_ERROR',
      message: err.message || 'Gagal memuat daftar tagihan dari finance-service.',
    }
  } finally {
    loading.value = false
  }
}

async function handlePay(inv) {
  if (payingCode.value) return
  feedback.value = null
  payingCode.value = inv.invoice_code

  try {
    const result = await payFinanceInvoice(inv.invoice_code)
    feedback.value = {
      type: 'success',
      title: `Tagihan ${result?.invoice_code || inv.invoice_code} berhasil dilunasi`,
      detail: `Status: PAID · Lunas pada ${formatDateTime(result?.paid_at)} · Nominal ${formatRupiah(inv.total_amount)}`,
    }
    await loadData()
  } catch (err) {
    if (err.status === 409 || err.code === 'ALREADY_PAID') {
      feedback.value = {
        type: 'conflict',
        title: `Konflik Pelunasan (409 ${err.code || 'ALREADY_PAID'})`,
        detail: `${err.message || 'Tagihan sudah lunas'}. Tagihan ${inv.invoice_code} kemungkinan baru saja dilunasi oleh kasir lain secara bersamaan. Daftar tagihan otomatis disegarkan.`,
      }
      await loadData()
    } else {
      feedback.value = {
        type: 'error',
        title: `Gagal melunasi ${inv.invoice_code} (${err.code || 'ERROR'})`,
        detail: err.message || 'Terjadi kesalahan saat memproses pelunasan.',
      }
    }
  } finally {
    payingCode.value = null
  }
}

watch(statusFilter, () => {
  loadData()
})

onMounted(() => {
  loadMasterLookup()
  loadData()
})
</script>

<template>
  <section class="grid grid-cols-1 gap-3 lg:grid-cols-12">
    <!-- KOLOM KIRI: RINGKASAN KAS & INFO LOCKING -->
    <div class="flex flex-col gap-3 lg:col-span-4">
      <article class="card c-forest in p-6 flex flex-col justify-between gap-4">
        <div class="flex items-center justify-between gap-2">
          <span class="tag bg-lime text-ink">Loket Kasir</span>
          <span class="text-[11px] text-white/75">SELECT ... FOR UPDATE</span>
        </div>
        <div>
          <div class="text-xs text-white/75">Total Kas Terbayar (PAID)</div>
          <div class="mt-1 text-3xl font-medium tracking-tight text-white">
            {{ formatRupiah(summary.total_revenue) }}
          </div>
          <div
            class="mt-3 flex items-center justify-between rounded-2xl bg-white/10 px-3.5 py-2.5 text-xs text-white/90"
          >
            <span>Piutang Belum Lunas</span>
            <span class="font-semibold text-lime">
              {{ formatRupiah(summary.total_unpaid) }}
            </span>
          </div>
        </div>
      </article>

      <article class="card c-lime in p-6 flex flex-1 flex-col justify-between gap-4">
        <div class="flex items-center justify-between gap-2">
          <span class="tag bg-white/60">Kontrol Konkurensi</span>
          <span class="text-xs font-semibold text-ink">
            {{ unpaidCountInView }} belum lunas
          </span>
        </div>
        <div class="flex flex-col gap-2">
          <div class="text-xs font-semibold text-ink">
            <code>POST /api/finance/invoices/{code}/pay</code>
          </div>
          <p class="m-0 text-xs leading-relaxed text-ink/80">
            Pelunasan dilindungi PostgreSQL <b>pessimistic locking</b>. Jika dua
            kasir melunasi tagihan yang sama secara bersamaan, permintaan kedua
            akan ditolak dengan <code>409 ALREADY_PAID</code> dan daftar otomatis
            disegarkan.
          </p>
        </div>
        <button
          type="button"
          class="btn-black self-start !px-4 !py-2 !text-xs disabled:opacity-50"
          :disabled="loading"
          @click="loadData"
        >
          {{ loading ? 'Menyegarkan...' : 'Muat Ulang Tagihan' }}
        </button>
      </article>
    </div>

    <!-- KOLOM KANAN: ANTREAN TAGIHAN & AKSI LUNASI -->
    <article
      class="card c-white in p-6 lg:col-span-8 flex flex-col gap-4"
    >
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span class="tag">GET /api/finance/invoices</span>
          <h1 class="mt-2 text-xl font-medium tracking-tight text-ink">
            Antrean Pelunasan Kasir
          </h1>
        </div>

        <!-- FILTER STATUS ALL / UNPAID / PAID -->
        <div
          class="inline-flex items-center gap-1 rounded-full bg-frame p-1"
          role="tablist"
          aria-label="Filter Status Tagihan"
        >
          <button
            v-for="tab in STATUS_FILTERS"
            :key="tab.value"
            type="button"
            role="tab"
            :aria-selected="statusFilter === tab.value"
            class="rounded-full px-3.5 py-1.5 text-xs font-medium transition"
            :class="
              statusFilter === tab.value
                ? 'bg-ink text-white shadow-sm'
                : 'text-muted hover:text-ink'
            "
            @click="statusFilter = tab.value"
          >
            {{ tab.label }}
          </button>
        </div>
      </div>

      <!-- FEEDBACK PELUNASAN (SUCCESS / 409 CONFLICT / ERROR) -->
      <div
        v-if="feedback"
        class="flex items-start justify-between gap-3 rounded-2xl p-4 text-xs leading-relaxed"
        :class="{
          'bg-lime/70 text-ink': feedback.type === 'success',
          'border border-amber-300 bg-amber-50 text-amber-900':
            feedback.type === 'conflict',
          'border border-red-200 bg-red-50 text-red-800':
            feedback.type === 'error',
        }"
      >
        <div>
          <div class="font-semibold">{{ feedback.title }}</div>
          <div class="mt-0.5 opacity-90">{{ feedback.detail }}</div>
        </div>
        <button
          type="button"
          class="rounded-full bg-black/10 px-2 py-0.5 text-[11px] font-semibold hover:bg-black/15"
          aria-label="Tutup notifikasi"
          @click="feedback = null"
        >
          ✕
        </button>
      </div>

      <!-- ERROR MEMUAT DATA -->
      <div
        v-if="loadError"
        class="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 p-4 text-xs text-red-800"
      >
        <div>
          <div class="font-semibold">
            Gagal memuat tagihan ({{ loadError.code }})
          </div>
          <div class="mt-0.5">{{ loadError.message }}</div>
        </div>
        <button
          type="button"
          class="rounded-full bg-red-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-red-800"
          @click="loadData"
        >
          Coba Lagi
        </button>
      </div>

      <!-- LOADING STATE -->
      <div
        v-else-if="loading && invoices.length === 0"
        class="flex flex-col gap-2.5"
      >
        <div
          v-for="n in 3"
          :key="n"
          class="h-16 animate-pulse rounded-2xl bg-frame"
        ></div>
      </div>

      <!-- EMPTY STATE -->
      <div
        v-else-if="filteredInvoices.length === 0"
        class="flex flex-1 flex-col items-center justify-center rounded-2xl bg-frame px-6 py-10 text-center text-xs text-muted"
      >
        <div class="font-semibold text-ink">Tidak ada tagihan ditemukan</div>
        <p class="mt-1 max-w-md">
          {{
            searchQuery.trim()
              ? `Tidak ada tagihan yang cocok dengan pencarian "${searchQuery}".`
              : statusFilter === 'UNPAID'
                ? 'Seluruh tagihan saat ini sudah lunas.'
                : 'Belum ada tagihan pada kategori ini.'
          }}
        </p>
      </div>

      <!-- DAFTAR TAGIHAN -->
      <div v-else class="flex flex-col gap-2.5">
        <div class="flex items-center justify-between px-1 text-[11px] text-muted">
          <span>Menampilkan {{ filteredInvoices.length }} tagihan</span>
          <span>Urutan: terbaru terbit</span>
        </div>

        <div
          v-for="inv in filteredInvoices"
          :key="inv.invoice_code"
          class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-frame px-4 py-3.5 text-xs transition hover:bg-peri/20"
        >
          <div class="flex min-w-0 items-center gap-3">
            <span
              class="grid h-10 w-10 flex-none place-items-center rounded-full text-[10px] font-bold"
              :class="UNIT_META[inv.unit_type]?.badgeClass || 'bg-ink text-white'"
            >
              {{ UNIT_META[inv.unit_type]?.short || inv.unit_type.slice(0, 3) }}
            </span>
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-1.5 font-semibold text-ink">
                <span>{{ inv.customer_code }}</span>
                <span v-if="getCustomerName(inv.customer_code)" class="font-medium text-ink/80">
                  · {{ getCustomerName(inv.customer_code) }}
                </span>
              </div>
              <div class="mt-0.5 text-[11px] text-muted">
                <code>{{ inv.invoice_code }}</code> · {{ getUnitLabel(inv.unit_type) }} ·
                {{ formatUsageDetail(inv) }}
              </div>
              <div class="mt-0.5 text-[10px] text-muted">
                Terbit: {{ formatDateTime(inv.issued_at) }}
                <template v-if="inv.paid_at">
                  · Lunas: {{ formatDateTime(inv.paid_at) }}
                </template>
              </div>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2.5">
            <span class="text-sm font-bold text-ink">
              {{ formatRupiah(inv.total_amount) }}
            </span>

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

            <button
              v-if="inv.status === 'UNPAID'"
              type="button"
              class="rounded-full bg-ink px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-forest disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="payingCode !== null"
              @click="handlePay(inv)"
            >
              {{
                payingCode === inv.invoice_code
                  ? 'Melunasi...'
                  : 'Lunasi Tagihan'
              }}
            </button>
          </div>
        </div>
      </div>
    </article>
  </section>
</template>
