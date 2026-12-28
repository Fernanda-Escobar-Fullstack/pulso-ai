import { useState } from "react";
import type { Line, Product } from "../lib/types";
import { money, quantity, unitName } from "../lib/format";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Modal, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Field, FormModal, LineEditor, DeleteDialog } from "../ui/forms";
import { LocalMedia, PrivateMedia } from "../chat/media";
import { Icon } from "../ui/icons";

export function ProductsPage() {
    const { catalog, loading, error, api } = useWorkspace();
    const [search, setSearch] = useState("");
    const [selected, setSelected] = useState("");
    const [editing, setEditing] = useState<Product | "new" | null>(null);
    const [recipe, setRecipe] = useState<Product | null>(null);
    const [deleting, setDeleting] = useState<Product | null>(null);
    const products = catalog.products.filter((item) => item.name.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
    const product = catalog.products.find((item) => item.id === selected);
    return (
        <div className="page-content">
            <PageTitle
                title="Productos"
                description="Precios, imágenes y recetas."
                action={
                    <button className="button primary" onClick={() => setEditing("new")}>
                        <Icon name="plus" size={18} />
                        Añadir producto
                    </button>
                }
            />
            <div className="search-box">
                <Icon name="search" />
                <input aria-label="Buscar productos" placeholder="Buscar en mi catálogo…" value={search} onChange={(event) => setSearch(event.target.value)} />
            </div>
            <Notice error={error} />
            {loading ? (
                <Skeleton />
            ) : products.length ? (
                <div className="product-grid">
                    {products.map((item) => (
                        <ProductCard key={item.id} item={item} onSelect={setSelected} />
                    ))}
                </div>
            ) : (
                <Empty icon="products" title={search ? "No encontramos ese producto" : "Tu carta empieza aquí"}>
                    <p>Crea un producto, añade su receta y conoce su costo real.</p>
                </Empty>
            )}
            {product && (
                <ProductDetail
                    product={product}
                    onClose={() => setSelected("")}
                    onEdit={() => setEditing(product)}
                    onRecipe={() => setRecipe(product)}
                    onDelete={() => setDeleting(product)}
                />
            )}
            {editing && <ProductForm item={editing} onClose={() => setEditing(null)} />}
            {recipe && <RecipeForm product={recipe} onClose={() => setRecipe(null)} />}
            {deleting && (
                <DeleteDialog
                    title="¿Archivar este producto?"
                    description={`${deleting.name} saldrá del catálogo activo. Sus ventas y recetas históricas se conservan.`}
                    onClose={() => setDeleting(null)}
                    onDelete={async () => {
                        await api.remove(`${api.root}/products/${deleting.id}`);
                        setSelected("");
                    }}
                />
            )}
        </div>
    );
}
function ProductDetail({
    product,
    onClose,
    onEdit,
    onRecipe,
    onDelete,
}: {
    product: Product;
    onClose: () => void;
    onEdit: () => void;
    onRecipe: () => void;
    onDelete: () => void;
}) {
    return (
        <Modal title={product.name} onClose={onClose} wide>
            <div className="product-detail">
                <div className="detail-photo">
                    {product.photo_id ? (
                        <PrivateMedia asset={{ id: product.photo_id, name: product.name, content_type: "image/jpeg", size_bytes: null }} />
                    ) : (
                        <Icon name="products" size={64} />
                    )}
                </div>
                <div>
                    <div className="detail-numbers">
                        {[
                            ["Costo actual / unidad", money(product.recipe?.unit_cost)],
                            ["Precio de venta", money(product.sale_price)],
                            ["Ganancia bruta / unidad", money(product.gross_profit)],
                            ["Margen bruto", product.gross_margin_percent == null ? "No disponible" : `${quantity(product.gross_margin_percent)}%`],
                        ].map(([label, value]) => (
                            <div key={label}>
                                <span>{label}</span>
                                <strong>{value}</strong>
                            </div>
                        ))}
                    </div>
                    <p className="footnote">La ganancia bruta no descuenta los gastos operativos.</p>
                    <div className="button-row">
                        <button className="button primary" onClick={onEdit}>
                            Editar producto
                        </button>
                        <button className="button subtle" onClick={onRecipe}>
                            Actualizar receta
                        </button>
                    </div>
                </div>
            </div>
            <RecipeDetail product={product} />
            <button className="link danger" onClick={onDelete}>
                Archivar producto
            </button>
        </Modal>
    );
}
function ProductForm({ item, onClose }: { item: Product | "new"; onClose: () => void }) {
    const { api } = useWorkspace();
    const isNew = item === "new";
    const [photo, setPhoto] = useState<File | null>(null);
    async function save(data: FormData) {
        const file = data.get("photo");
        const body = new FormData();
        const photoId = async () => {
            if (!(file instanceof File) || !file.size) return isNew ? null : item.photo_id;
            body.set("file", file);
            return (await api.request<{ id: string }>(`${api.root}/media`, { method: "POST", body })).id;
        };
        await api.save(
            `${api.root}/products${isNew ? "" : `/${item.id}`}`,
            { name: data.get("name"), sale_price: data.get("price") || null, photo_id: await photoId() },
            isNew ? "POST" : "PATCH",
        );
    }
    return (
        <FormModal title={isNew ? "Añadir producto" : "Editar producto"} onSave={save} onClose={onClose}>
            <Field label="Nombre del producto" name="name" defaultValue={isNew ? "" : item.name} maxLength={160} required />
            <Field
                label="Precio habitual de venta (Bs)"
                name="price"
                type="number"
                min="0"
                step="0.01"
                defaultValue={isNew ? "" : (item.sale_price ?? "")}
                placeholder="Sin configurar"
            />
            <Field
                label="Imagen del producto"
                name="photo"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(event) => setPhoto(event.target.files?.[0] ?? null)}
            />
            {photo && <LocalMedia file={photo} />}
            <p className="footnote">Cambiar el precio habitual no modifica las ventas anteriores.</p>
        </FormModal>
    );
}
function RecipeForm({ product, onClose }: { product: Product; onClose: () => void }) {
    const { api, catalog } = useWorkspace();
    const [lines, setLines] = useState<Line[]>(
        product.recipe?.items.map((item) => ({ itemId: item.ingredient_id, quantity: item.quantity, unit: item.unit, price: "" })) ?? [
            { itemId: "", quantity: "1", unit: "kg", price: "" },
        ],
    );
    async function save(data: FormData) {
        await api.save(`${api.root}/products/${product.id}/recipes`, {
            yield_units: data.get("yield"),
            preparation: product.recipe?.preparation ?? "",
            items: lines.map((line) => ({ ingredient_id: line.itemId, quantity: line.quantity, unit: line.unit })),
        });
    }
    return (
        <FormModal title={`Receta de ${product.name}`} onSave={save} onClose={onClose} wide submit="Guardar nueva versión">
            <Field
                label="Porciones que produce la receta"
                name="yield"
                type="number"
                min="0.001"
                step="0.001"
                defaultValue={product.recipe?.yield_units ?? "1"}
                required
            />
            <LineEditor mode="recipe" lines={lines} setLines={setLines} options={catalog.ingredients} />
            <p className="footnote">Se conservarán las versiones anteriores. Pulso calcula el costo con los precios registrados.</p>
        </FormModal>
    );
}

function ProductCard({ item, onSelect }: { item: Product; onSelect: (id: string) => void }) {
    return (
        <button className="product-card" key={item.id} onClick={() => onSelect(item.id)}>
            <div className="product-image">
                {item.photo_id ? (
                    <PrivateMedia compact asset={{ id: item.photo_id, name: item.name, content_type: "image/jpeg", size_bytes: null }} />
                ) : (
                    <Icon name="products" size={42} />
                )}
                <span className={`badge ${item.recipe?.unit_cost == null ? "warning" : ""}`}>
                    {item.recipe?.unit_cost == null ? "Costo incompleto" : "Con receta"}
                </span>
            </div>
            <div className="product-card-body">
                <h3>{item.name}</h3>
                <div>
                    <span>Costo de producción</span>
                    <strong>{money(item.recipe?.unit_cost)}</strong>
                </div>
                <div>
                    <span>Precio habitual</span>
                    <strong>{money(item.sale_price)}</strong>
                </div>
                <footer>
                    <span>
                        Ganancia bruta <strong>{money(item.gross_profit)}</strong>
                    </span>
                    <Icon name="arrow" size={18} />
                </footer>
            </div>
        </button>
    );
}

function RecipeDetail({ product }: { product: Product }) {
    return (
        <section className="recipe-detail">
            <div className="section-heading">
                <h3>Receta e ingredientes</h3>
                {product.recipe && (
                    <span className="badge">
                        Versión {product.recipe.version_number} · {quantity(product.recipe.yield_units)}{" "}
                        {Number(product.recipe.yield_units) === 1 ? "porción" : "porciones"}
                    </span>
                )}
            </div>
            {!product.recipe ? (
                <Empty icon="products" title="Falta la receta">
                    <p>Añade sus ingredientes para calcular el costo de producción.</p>
                </Empty>
            ) : (
                <>
                    <Notice
                        error={product.recipe.missing_prices.length ? `Costo incompleto. Faltan precios de: ${product.recipe.missing_prices.join(", ")}.` : ""}
                    />
                    <div className="table-scroll">
                        <table>
                            <thead>
                                <tr>
                                    <th>Ingrediente</th>
                                    <th>Cantidad</th>
                                    <th>Precio vigente</th>
                                    <th>Costo</th>
                                </tr>
                            </thead>
                            <tbody>
                                {product.recipe.items.map((item) => (
                                    <tr key={item.ingredient_id}>
                                        <td>{item.ingredient_name}</td>
                                        <td>
                                            {quantity(item.quantity)} {unitName(item.unit)}
                                        </td>
                                        <td>
                                            {item.unit_price == null
                                                ? "Sin precio"
                                                : `${preciseMoney(item.unit_price)} / ${unitName(item.base_unit ?? item.unit)}`}
                                        </td>
                                        <td>{preciseMoney(item.cost)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    <p className="footnote">
                        Total: {money(product.recipe.total_cost)} · Por porción: {money(product.recipe.unit_cost)}. El total se redondea al final.
                    </p>
                </>
            )}
        </section>
    );
}

function preciseMoney(value: string | null | undefined): string {
    return value == null
        ? "No disponible"
        : new Intl.NumberFormat("es-BO", { style: "currency", currency: "BOB", minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(Number(value));
}
