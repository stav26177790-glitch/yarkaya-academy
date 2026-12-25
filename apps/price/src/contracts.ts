/** Boundaries for later architecture; no server, storage, auth or CRM implementation. */
import type { Dataset, Result } from "./engine.ts";
export interface PriceRepository { loadVersion(id:string):Promise<Dataset> }
export interface OrderRevision { id:string; rateVersion:string; lines:Result[]; revision:number }
export interface OrderRepository { load(id:string):Promise<OrderRevision|null>; save(revision:OrderRevision):Promise<void> }
export interface AcademyLink { productId:string; verifiedLessonUrl:string|null }
