<script setup>
import { computed, onMounted, ref } from 'vue'
import RoleSwitcher from '../components/RoleSwitcher.vue'
import UnitUsagePanel from '../components/UnitUsagePanel.vue'
import { useNavigation } from '../composables/useNavigation'
import { useRole } from '../composables/useRole'

const { goToLanding } = useNavigation()
const { activeRole, activeRoleMeta, setRole } = useRole()

const searchQuery = ref('')

const workspaceTabs = [
  { role: 'ADMIN_UNIT', label: 'Input Unit', badge: 'ADMIN_UNIT', icon: '✎' },
  { role: 'KASIR', label: 'Loket Kasir', badge: 'KASIR', icon: 'Rp' },
  { role: 'KEPALA_DESA', label: 'Dashboard Kepala Desa', badge: 'KEPALA_DESA', icon: '⊞' },
]

const sampleInvoices = ref([
  {
    invoice_code: 'INV-20261120-0001',
    customer_code: 'PLG-001',
    customer_name: 'Budi Santoso',
    unit_type: 'AIR',
    unit_label: 'Air Bersih',
    detail: '15,5 m³ × Rp 2.500',
    amount: 'Rp 38.750',
    status: 'UNPAID',
  },
  {
    invoice_code: 'INV-20261120-0002',
    customer_code: 'PLG-002',
    customer_name: 'Siti Aminah',
    unit_type: 'SAMPAH',
    unit_label: 'Pengelolaan Sampah',
    detail: '1 bulan × Rp 15.000',
    amount: 'Rp 15.000',
    status: 'PAID',
  },
  {
    invoice_code: 'INV-20261120-0003',
    customer_code: 'PLG-003',
    customer_name: 'Ahmad Fauzi',
    unit_type: 'ALSINTAN',
    unit_label: 'Sewa Alsintan',
    detail: '3 jam × Rp 50.000',
    amount: 'Rp 150.000',
    status: 'UNPAID',
  },
  {
    invoice_code: 'INV-20261120-0004',
    customer_code: 'PLG-004',
    customer_name: 'Dewi Lestari',
    unit_type: 'AIR',
    unit_label: 'Air Bersih',
    detail: '8,6 m³ × Rp 2.500',
    amount: 'Rp 21.500',
    status: 'PAID',
  },
])

const filteredInvoices = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return sampleInvoices.value
  return sampleInvoices.value.filter(
    (inv) =>
      inv.customer_code.toLowerCase().includes(q) ||
      inv.customer_name.toLowerCase().includes(q) ||
      inv.invoice_code.toLowerCase().includes(q) ||
      inv.unit_type.toLowerCase().includes(q)
  )
})

const calendarDays = [
  { day: 1, state: 'forest' },
  { day: 2, state: 'normal' },
  { day: 3, state: 'normal' },
  { day: 4, state: 'normal' },
  { day: 5, state: 'lime' },
  { day: 6, state: 'normal' },
  { day: 7, state: 'normal' },
  { day: 8, state: 'normal' },
  { day: 9, state: 'normal' },
  { day: 10, state: 'lime' },
  { day: 11, state: 'normal' },
  { day: 12, state: 'normal' },
  { day: 13, state: 'normal' },
  { day: 14, state: 'normal' },
  { day: 15, state: 'normal' },
  { day: 16, state: 'normal' },
  { day: 17, state: 'normal' },
  { day: 18, state: 'normal' },
  { day: 19, state: 'normal' },
  { day: 20, state: 'today' },
  { day: 21, state: 'normal' },
  { day: 22, state: 'normal' },
  { day: 23, state: 'normal' },
  { day: 24, state: 'normal' },
  { day: 25, state: 'due' },
  { day: 26, state: 'normal' },
  { day: 27, state: 'normal' },
  { day: 28, state: 'normal' },
]

const unitBadgeColor = {
  AIR: 'bg-air text-white',
  SAMPAH: 'bg-sampah text-white',
  ALSINTAN: 'bg-alsintan text-white',
}

onMounted(() => {
  document.body.style.setProperty('--g1', '#dee7da')
  document.body.style.setProperty('--g2', '#c9d6ee')
})
</script>

<template>
  <div class="frame">
    <!-- NAV SELARAS LANDING PAGE -->
    <header class="nav flex-wrap">
      <div class="flex flex-wrap items-center gap-3">
        <button
          type="button"
          class="logo bg-transparent p-0"
          aria-label="Kembali ke Landing Page SIUDES"
          @click="goToLanding"
        >
          <i></i>SIUDES
        </button>
        <span class="tag">
          {{
            activeRole === 'KEPALA_DESA'
              ? '1 / Dashboard Kepala Desa'
              : activeRole === 'KASIR'
                ? '2 / Loket Kasir'
                : '3 / Input Pemakaian Unit'
          }}
        </span>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <div class="relative hidden md:block">
          <input
            v-model="searchQuery"
            type="search"
            placeholder="Cari pelanggan (PLG-001)..."
            class="w-56 rounded-full border border-black/5 bg-white px-4 py-2 text-xs text-ink placeholder:text-muted outline-none transition focus:border-peri-deep"
          />
        </div>
        <RoleSwitcher />
        <button
          type="button"
          class="btn-white border border-black/10 !py-2 !px-4 text-xs font-medium"
          @click="goToLanding"
        >
          ← Kembali ke Landing
        </button>
      </div>
    </header>

    <!-- TAB NAVIGASI WORKSPACE TERSINKRONISASI DENGAN ROLESWITCHER -->
    <nav
      class="mt-1 flex flex-wrap items-center justify-between gap-3 rounded-card bg-white/80 p-2"
      aria-label="Navigasi Mode Workspace"
    >
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          v-for="tab in workspaceTabs"
          :key="tab.role"
          type="button"
          class="inline-flex items-center gap-2 rounded-2xl px-4 py-2 text-xs font-medium transition-all"
          :class="
            activeRole === tab.role
              ? 'bg-ink text-white shadow-sm'
              : 'bg-transparent text-muted hover:bg-frame hover:text-ink'
          "
          @click="setRole(tab.role)"
        >
          <span>{{ tab.label }}</span>
          <span
            class="rounded-full px-2 py-0.5 text-[10px]"
            :class="
              activeRole === tab.role
                ? 'bg-lime text-ink'
                : 'bg-frame text-muted'
            "
          >
            {{ tab.badge }}
          </span>
        </button>
      </div>
      <span class="px-2 text-[11px] text-muted">
        Header aktif: <code>X-User-Role: {{ activeRole }}</code>
      </span>
    </nav>

    <!-- LAYOUT UTAMA: SIDEBAR RAIL (BE.RUN STYLE) + BENTO STAGE -->
    <div class="mt-3 flex flex-col gap-3 lg:flex-row">
      <!-- SIDEBAR RAIL -->
      <aside
        class="flex flex-row items-center justify-between gap-3 lg:w-16 lg:flex-col lg:py-1"
        aria-label="Sidebar Navigasi Cepat"
      >
        <div
          class="flex flex-row items-center gap-2 rounded-full bg-white p-2 shadow-sm lg:flex-col"
        >
          <button
            v-for="tab in workspaceTabs"
            :key="`rail-${tab.role}`"
            type="button"
            class="grid h-10 w-10 place-items-center rounded-full text-sm font-semibold transition"
            :class="
              activeRole === tab.role
                ? 'bg-forest text-lime shadow-sm'
                : 'bg-transparent text-muted hover:bg-frame hover:text-ink'
            "
            :title="tab.label"
            @click="setRole(tab.role)"
          >
            {{ tab.icon }}
          </button>
        </div>

        <div
          class="hidden flex-col items-center gap-2 rounded-full bg-white p-2 shadow-sm lg:flex"
        >
          <span
            class="grid h-10 w-10 place-items-center rounded-full text-xs text-muted"
            title="Stream SSE Aktif"
          >
            🔔
          </span>
          <span
            class="grid h-10 w-10 place-items-center rounded-full text-xs text-muted"
            title="Konfigurasi Unit"
          >
            ⚙
          </span>
        </div>

        <div
          class="grid h-11 w-11 place-items-center rounded-full border-2 border-forest bg-lime text-xs font-bold text-ink shadow-sm"
          :title="`Peran Aktif: ${activeRoleMeta.label}`"
        >
          {{ activeRoleMeta.badge }}
        </div>
      </aside>

      <!-- BENTO STAGE SESUAI PERAN -->
      <div class="min-w-0 flex-1">
        <!-- 1. MODE ADMIN_UNIT -->
        <div v-if="activeRole === 'ADMIN_UNIT'">
          <article
            class="card c-peri in p-6 flex flex-col justify-between gap-2"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="tag bg-white/80">Peran Aktif · {{ activeRoleMeta.code }}</span>
              <span class="text-xs font-medium text-ink/75">
                {{ activeRoleMeta.endpoints.join(' · ') }}
              </span>
            </div>
            <div>
              <h1 class="m-0 text-2xl font-medium tracking-tight">
                Workspace {{ activeRoleMeta.label }}
              </h1>
              <p class="mt-1 max-w-2xl text-sm text-ink/80">
                {{ activeRoleMeta.description }}
              </p>
            </div>
          </article>
          <UnitUsagePanel />
        </div>

        <!-- 2. MODE KEPALA_DESA (BENTO DASHBOARD BE.RUN x LANDING PAGE) -->
        <div v-else-if="activeRole === 'KEPALA_DESA'" class="flex flex-col gap-3">
          <!-- BENTO ROW 1 -->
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
                    Total terbit: <b>Rp 18.450.000</b> · Kabupaten Jember
                  </p>
                </div>

                <ul class="m-0 flex list-none flex-col gap-2 p-0 text-xs font-semibold text-ink">
                  <li class="flex items-center gap-2">
                    <span class="h-2.5 w-2.5 rounded-full bg-air"></span>
                    <span>AIR BERSIH — Rp 8.950.000 (Rp 2.500/m³)</span>
                  </li>
                  <li class="flex items-center gap-2">
                    <span class="h-2.5 w-2.5 rounded-full bg-alsintan"></span>
                    <span>ALSINTAN — Rp 5.400.000 (Rp 50.000/jam)</span>
                  </li>
                  <li class="flex items-center gap-2">
                    <span class="h-2.5 w-2.5 rounded-full bg-sampah"></span>
                    <span>SAMPAH — Rp 4.100.000 (Rp 15.000/bulan)</span>
                  </li>
                </ul>
              </div>

              <!-- GELEMBUNG PROPORSIONAL -->
              <div class="relative mx-auto h-56 w-64 flex-none sm:mx-0">
                <div
                  class="absolute right-0 top-3 flex h-36 w-36 flex-col items-center justify-center rounded-full bg-air text-white shadow-md"
                >
                  <span class="text-base font-semibold">Rp 8,95 Jt</span>
                  <span class="text-[11px] opacity-85">AIR BERSIH</span>
                </div>
                <div
                  class="absolute bottom-1 left-4 flex h-28 w-28 flex-col items-center justify-center rounded-full bg-lime text-ink shadow-sm"
                >
                  <span class="text-sm font-semibold">Rp 5,40 Jt</span>
                  <span class="text-[10px] font-medium opacity-80">ALSINTAN</span>
                </div>
                <div
                  class="absolute left-6 top-1 flex h-20 w-20 flex-col items-center justify-center rounded-full bg-white text-ink shadow-sm"
                >
                  <span class="text-xs font-semibold">Rp 4,10 Jt</span>
                  <span class="text-[10px] text-sampah">SAMPAH</span>
                </div>
              </div>
            </article>

            <!-- KALENDER KAS & LIVE SSE (DARK INK CARD) -->
            <article
              class="card in bg-ink p-6 text-white lg:col-span-5 flex flex-col justify-between gap-4"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="text-sm font-medium">Kalender Kas &amp; Live SSE</span>
                <span
                  class="inline-flex items-center gap-1.5 rounded-full bg-lime px-2.5 py-1 text-[10px] font-bold text-ink"
                >
                  <span class="h-1.5 w-1.5 rounded-full bg-forest"></span>
                  SSE LIVE
                </span>
              </div>

              <div>
                <div
                  class="mb-2 grid grid-cols-7 text-center text-[11px] font-medium text-white/45"
                >
                  <span>S</span><span>S</span><span>R</span><span>K</span><span>J</span><span>S</span><span>M</span>
                </div>
                <div class="grid grid-cols-7 gap-y-1.5 text-center text-xs">
                  <div
                    v-for="d in calendarDays"
                    :key="d.day"
                    class="flex items-center justify-center"
                  >
                    <span
                      class="grid h-7 w-7 place-items-center rounded-full text-xs transition"
                      :class="{
                        'bg-forest font-semibold text-white': d.state === 'forest',
                        'bg-lime font-bold text-ink': d.state === 'lime',
                        'border-2 border-lime font-bold text-lime': d.state === 'today',
                        'bg-alsintan font-bold text-white': d.state === 'due',
                        'text-white/75': d.state === 'normal',
                      }"
                    >
                      {{ d.day }}
                    </span>
                  </div>
                </div>
              </div>

              <div
                class="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3 text-[11px] text-white/75"
              >
                <span>○ Hari Ini (20)</span>
                <span>● Lunas (124)</span>
                <span>● Jatuh Tempo (25)</span>
              </div>
            </article>
          </div>

          <!-- BENTO ROW 2 -->
          <div class="grid grid-cols-1 gap-3 lg:grid-cols-12">
            <!-- KOLOM KIRI BERTUMPUK: RASIO PELUNASAN & PIUTANG -->
            <div class="flex flex-col gap-3 lg:col-span-5">
              <article
                class="card c-lime in p-5 flex items-center justify-between gap-4"
              >
                <div class="flex flex-col gap-1.5">
                  <span class="tag bg-white/60 self-start">Rasio Pelunasan</span>
                  <div class="text-lg font-semibold text-ink">124 / 142 Tagihan Lunas</div>
                  <button
                    type="button"
                    class="btn-black mt-1 self-start !px-3.5 !py-1.5 !text-xs"
                    @click="setRole('KASIR')"
                  >
                    Buka Kasir ↗
                  </button>
                </div>
                <div class="relative flex-none">
                  <div
                    class="grid h-20 w-20 place-items-center rounded-full border-[5px] border-forest bg-white text-lg font-bold text-forest"
                  >
                    77%
                  </div>
                  <span
                    class="absolute -right-1 -top-1 rounded-full bg-ink px-2 py-0.5 text-[10px] font-bold text-white"
                  >
                    124/142
                  </span>
                </div>
              </article>

              <article
                class="card c-white in p-5 flex flex-1 flex-col justify-between gap-4"
              >
                <div class="flex items-center justify-between">
                  <span class="text-sm font-semibold text-ink">Piutang Belum Lunas</span>
                  <span class="text-sm font-bold text-alsintan">Rp 4.250.000</span>
                </div>

                <div class="pt-4">
                  <div class="relative h-3 w-full rounded-full bg-frame">
                    <span
                      class="absolute -top-7 left-[72%] -translate-x-1/2 rounded-full bg-ink px-2.5 py-0.5 text-[10px] font-semibold text-white"
                    >
                      Rp 14,2 Jt
                    </span>
                    <div class="h-3 w-[77%] rounded-full bg-forest"></div>
                  </div>
                </div>

                <div class="flex items-center justify-between text-[11px] font-medium text-muted">
                  <span>Rp 0</span>
                  <span>Total Terbit Rp 18,45 Jt</span>
                </div>
              </article>
            </div>

            <!-- KOLOM KANAN: STREAM TAGIHAN TERBARU (.c-white) -->
            <article
              class="card c-white in p-6 lg:col-span-7 flex flex-col justify-between gap-3"
            >
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h2 class="m-0 text-base font-semibold text-ink">
                  Stream Tagihan Terbaru
                </h2>
                <span class="tag">GET /api/finance/invoices</span>
              </div>

              <div class="flex flex-col gap-2.5">
                <div
                  v-for="inv in filteredInvoices"
                  :key="inv.invoice_code"
                  class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-frame px-4 py-3 text-xs"
                >
                  <div class="flex items-center gap-3">
                    <span
                      class="grid h-9 w-9 place-items-center rounded-full text-[10px] font-bold"
                      :class="unitBadgeColor[inv.unit_type]"
                    >
                      {{ inv.unit_type === 'SAMPAH' ? 'SMP' : inv.unit_type === 'ALSINTAN' ? 'ALS' : 'AIR' }}
                    </span>
                    <div>
                      <div class="font-semibold text-ink">
                        {{ inv.customer_code }} · {{ inv.customer_name }}
                      </div>
                      <div class="text-[11px] text-muted">
                        {{ inv.unit_label }} · {{ inv.detail }}
                      </div>
                    </div>
                  </div>

                  <div class="flex items-center gap-2.5">
                    <span class="text-sm font-bold text-ink">{{ inv.amount }}</span>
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
                      class="rounded-full bg-ink px-3 py-1 text-xs font-medium text-white transition hover:bg-forest"
                      @click="setRole('KASIR')"
                    >
                      Bayar ↗
                    </button>
                    <span v-else class="px-2 text-xs font-medium text-muted">
                      Detail
                    </span>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </div>

        <!-- 3. MODE KASIR (LOKET PELUNASAN BENTO) -->
        <div v-else class="grid grid-cols-1 gap-3 lg:grid-cols-12">
          <div class="flex flex-col gap-3 lg:col-span-4">
            <article
              class="card c-forest in p-6 flex flex-col justify-between gap-4"
            >
              <div class="flex items-center justify-between">
                <span class="tag bg-lime text-ink">Loket Kasir</span>
                <span class="text-xs text-white/75">SELECT ... FOR UPDATE</span>
              </div>
              <div>
                <div class="text-3xl font-medium tracking-tight text-white">
                  Rp 14.200.000
                </div>
                <p class="mt-1 text-xs text-white/80">
                  Kas terbayar · Pessimistic locking mencegah pelunasan ganda (HTTP 409).
                </p>
              </div>
            </article>

            <article
              class="card c-lime in p-6 flex flex-1 flex-col justify-between gap-3"
            >
              <span class="tag bg-white/60 self-start">Endpoint Aktif</span>
              <div class="text-sm font-medium text-ink">
                <code>POST /api/finance/invoices/{code}/pay</code>
              </div>
              <p class="m-0 text-xs text-ink/75">
                Pelunasan pada tagihan yang sudah berstatus <b>PAID</b> akan otomatis ditolak dengan pesan konflik <i>"Tagihan sudah lunas"</i>.
              </p>
            </article>
          </div>

          <article
            class="card c-white in p-6 lg:col-span-8 flex flex-col justify-between gap-4"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span class="tag">Daftar Tagihan Pelanggan</span>
                <h2 class="mt-2 text-xl font-medium tracking-tight text-ink">
                  Antrean Pelunasan Kasir
                </h2>
              </div>
              <span class="text-xs text-muted">
                {{ filteredInvoices.length }} tagihan ditampilkan
              </span>
            </div>

            <div class="flex flex-col gap-2.5">
              <div
                v-for="inv in filteredInvoices"
                :key="`kasir-${inv.invoice_code}`"
                class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-frame px-4 py-3 text-xs"
              >
                <div class="flex items-center gap-3">
                  <span
                    class="grid h-9 w-9 place-items-center rounded-full text-[10px] font-bold"
                    :class="unitBadgeColor[inv.unit_type]"
                  >
                    {{ inv.unit_type === 'SAMPAH' ? 'SMP' : inv.unit_type === 'ALSINTAN' ? 'ALS' : 'AIR' }}
                  </span>
                  <div>
                    <div class="font-semibold text-ink">
                      {{ inv.customer_code }} · {{ inv.customer_name }}
                    </div>
                    <div class="text-[11px] text-muted">
                      {{ inv.invoice_code }} · {{ inv.detail }}
                    </div>
                  </div>
                </div>

                <div class="flex items-center gap-2.5">
                  <span class="text-sm font-bold text-ink">{{ inv.amount }}</span>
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
      </div>
    </div>

    <!-- FOOTER MINI -->
    <footer
      class="mt-4 flex flex-wrap items-center justify-between gap-3 px-3.5 py-4 text-xs text-muted"
    >
      <span>SIUDES · Design System Bento Grid (Albert Sans · Selaras Landing Page)</span>
      <span>Peran tersimpan di localStorage (<code>siudes_active_role</code>)</span>
    </footer>
  </div>
</template>
